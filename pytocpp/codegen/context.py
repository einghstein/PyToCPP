"""Program-wide facts shared by all emitters: names, usage, runtime symbols."""
from __future__ import annotations

import ast
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Optional

from ..abcs import TESTS
from ..errors import TranslateError
from ..model import ClassInfo, ModuleInfo, Program, SharedField, Special, StubFunc, VarInfo
from ..types import ANY, FuncT, type_of
from .comments import Comments
from .cpptypes import TypeSpeller
from .effects import EffectAnalysis
from .ranges import Ranges

_COMMENT_OR_STRING = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", re.S)
_NAME_BEFORE_PAREN = re.compile(r"([A-Za-z_]\w*)\s*\(")


def runtime_dir() -> Path:
    here = Path(__file__).resolve()
    for base in (here.parents[2], here.parents[1]):
        if (base / "runtime" / "pyrt").is_dir():
            return base / "runtime"
    return here.parents[2] / "runtime"


_NO_HEADER = {"builtins", "enum", "typing", "typing_extensions", "abc",
              "__future__", "contextlib", "collections.abc"}


def header_of(module: str) -> Optional[str]:
    """The runtime header of a Python standard module."""
    if module in _NO_HEADER:
        return None
    if module.split(".")[0] == "pygame":
        return "mod_pygame.hpp"
    return "mod_os.hpp" if module == "os.path" else f"mod_{module.replace('.', '_')}.hpp"


# What needs mod_functools.hpp; the rest is resolved when translating.
_FUNCTOOLS = {"reduce", "partial", "cmp_to_key"}


def module_headers(program: Program, identifiers: set[str]) -> list[str]:
    """The headers of the Python modules a program uses."""
    needed = set(program.stub_modules) - {"functools"}
    if identifiers & _FUNCTOOLS or any(f.cache for f in program.functions):
        needed.add("functools")
    if not identifiers & {"fields", "is_dataclass"}:
        needed.discard("dataclasses")               # the rest is done when translating
    if not identifiers & {"deque", "defaultdict", "Counter", "OrderedDict", "ChainMap"}:
        needed.discard("collections")               # namedtuple needs no runtime support
    return sorted({h for m in needed if (h := header_of(m)) is not None})


def runtime_functions(headers: list[str]) -> frozenset[str]:
    """Functions that argument-dependent lookup can find in a program with these headers."""
    folder = runtime_dir() / "pyrt"
    todo = [p.name for p in folder.glob("*.hpp") if not p.name.startswith("mod_")] + headers
    seen: set[str] = set()
    found: set[str] = set()
    while todo:
        header = todo.pop()
        if header not in seen:
            seen.add(header)
            names, more = _functions_of(folder / header)
            found |= names
            todo += more
    return frozenset(found)


@lru_cache(maxsize=None)
def _functions_of(path: Path) -> tuple[set[str], list[str]]:
    """The functions a header declares, and the module headers it includes."""
    source = path.read_text(encoding="utf-8")
    text = _COMMENT_OR_STRING.sub('""', source)
    text = re.sub(r"^\s*#.*?(?<!\\)$", "", text, flags=re.M | re.S)
    found: set[str] = set()
    for match in re.finditer(r"\bfriend\b[^;{]*", text):
        found.update(_NAME_BEFORE_PAREN.findall(match.group()))
    found.update(_namespace_level_functions(text))
    return found, re.findall(r'#include "(mod_\w+\.hpp)"', source)


def _namespace_level_functions(text: str) -> Iterator[str]:
    stack: list[bool] = []              # is this brace a namespace?
    start = 0
    for match in re.finditer(r"[{};]", text):
        head = text[start:match.start()]
        start = match.end()
        at_namespace = all(stack)
        token = match.group()
        if token != "}" and at_namespace and "namespace" not in head:
            yield from _NAME_BEFORE_PAREN.findall(head)
        if token == "{":
            stack.append(bool(re.search(r"\bnamespace\b[^()]*$", head)))
        elif token == "}" and stack:
            stack.pop()


class Names:
    """Fresh identifiers for one top-level function."""

    def __init__(self, reserved: set[str]) -> None:
        self.used = set(reserved)

    def fresh(self, base: str) -> str:
        name, count = base, 1
        while name in self.used:
            count += 1
            name = f"{base}{count}"
        self.used.add(name)
        return name


class Generator:
    """Everything the emitters need to know about the whole program."""

    def __init__(self, program: Program) -> None:
        self.program = program
        self.options = program.options
        self.effects = EffectAnalysis(program)
        self.field_names = {n for c in program.classes for n in (*c.fields, *c.class_attrs)}
        self.effects.dynamic = program.all_open_attrs()
        self._in_init = False
        self._callees: set[int] = set()
        registry = getattr(program, "registry", None)
        self.registry = registry
        self.list_class = registry.cls("list") if registry is not None else None
        self.comments: dict[ModuleInfo, Comments] = {}
        self.identifiers: set[str] = set()          # every name in the sources
        self.caught: set[str] = set()               # names in `except ...:`
        self.opens_files = False
        self.member_names: set[str] = set()         # C++ names of variables and functions
        self.read: set[VarInfo] = set()             # variables somebody reads
        self.shared: set[VarInfo] = set()           # globals used outside top-level code
        self.function_names = False                 # does anything ask for f.__name__?
        self.compares_functions = False             # f == g, f in fs, {f: 1}
        self.asks_abcs = False                      # isinstance(x, collections.abc.Mapping) and so on
        self.record_calls: set[str] = set()         # of asdict, fields, replace: those called
        self.method_values: set[str] = set()        # methods read by name, not just called
        self.support: set[str] = set()              # helpers of support.py in use
        for module in program.modules:
            source = getattr(module, "source", None)
            if source is None:
                source = Path(module.path).read_text(encoding="utf-8-sig")
            self.comments[module] = Comments(source)
            self._scan(module.tree, module, True)
        for cls in program.classes:
            for group in (cls.fields, cls.class_attrs, cls.methods):
                self.member_names.update(info.cpp_name for info in group.values())
            self.member_names.update(cls.properties)
        for func in program.functions:
            self.member_names.add(func.cpp_name)
            self.member_names.update(info.cpp_name for info in func.locals.values())
        for module in program.modules:
            self.member_names.update(i.cpp_name for i in module.globals.values())
        self.ranges = Ranges(program)
        self.native = self.ranges.native            # the variables that are C++ ints
        self.headers = module_headers(program, self.identifiers)
        self.runtime_names = runtime_functions(self.headers)
        self._inner: dict[str, set[str]] = {}       # html: {pkg}, when there is a module pkg.html
        for module in program.modules:
            *outer, last = module.cpp_namespace.split("::")
            for i, part in enumerate([*outer, last]):
                if i:
                    self._inner.setdefault(part, set()).add("::".join([*outer, last][:i]))

    # -- pre-scan ----------------------------------------------------------
    def _scan(self, node: ast.AST, module: ModuleInfo, top: bool) -> None:
        if isinstance(node, ast.Name):
            self.identifiers.add(node.id)
            self._use(getattr(node, "sym", None), node.ctx, top)
        elif isinstance(node, ast.Attribute):
            self.identifiers.add(node.attr)
            if node.attr in ("__name__", "__qualname__"):
                ty = type_of(getattr(node.value, "ty", None) or ANY)
                self.function_names |= ty is ANY or isinstance(ty, FuncT)
            self._use(getattr(node, "sym", None), node.ctx, False)
            if not isinstance(node.ctx, ast.Load) and not (
                    self._in_init and getattr(node.value, "is_self", False)):
                sym = getattr(node, "sym", None)
                self.effects.mutable |= {i for _, i in sym.parts} if isinstance(sym, SharedField) else {sym}
        elif isinstance(node, ast.arg):
            self.identifiers.add(node.arg)
        elif isinstance(node, (ast.Compare, ast.Dict, ast.Set)):
            self.compares_functions |= any(
                isinstance(type_of(getattr(n, "ty", None) or ANY), FuncT) for n in
                ([node.left, *node.comparators] if isinstance(node, ast.Compare)
                 else node.keys if isinstance(node, ast.Dict) else node.elts) if n is not None)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            self.identifiers.add(node.name)
        asked = [*getattr(node, "classes", ()), getattr(getattr(node, "cls", None), "sym", None)]
        for c in asked:
            if isinstance(c, ClassInfo) and c.is_protocol:
                self.method_values.update(c.protocol_members())
        self.asks_abcs |= any(isinstance(c, Special) and c.name in TESTS for c in asked)
        call = getattr(node, "call", None)
        self.opens_files |= getattr(getattr(call, "target", None), "name", "") == "open" \
            and isinstance(call.target, StubFunc)
        if call is not None and call.kind == "special":
            if str(call.target).startswith(("dataclass_", "namedtuple_")):
                self.record_calls.add(call.target)
            if call.target in ("getattr", "hasattr"):
                name = getattr(node.args[1], "value", None)
                self.method_values |= {name} if isinstance(name, str) \
                    else self.program.all_open_attrs()
        if isinstance(node, ast.FormattedValue) or isinstance(node, ast.Call) and getattr(
                node.func, "id", "") in ("str", "repr", "print", "ascii", "format"):         # <function f at ...>
            self.function_names |= any(isinstance(type_of(getattr(n, "ty", None) or ANY), FuncT) for n in
                                       (node.args if isinstance(node, ast.Call) else [node.value]))
        if isinstance(node, ast.Call):
            self._callees.add(id(node.func))
        elif isinstance(node, ast.Attribute) and getattr(node, "access", "") == "dynamic" \
                and id(node) not in self._callees:
            self.method_values.add(node.attr)
        elif isinstance(node, ast.ExceptHandler) and node.type is not None:
            self.caught.update(n.attr if isinstance(n, ast.Attribute) else getattr(n, "id", "")
                               for n in ast.walk(node.type))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                self.identifiers.add(alias.asname or alias.name.split(".")[0])
                info = getattr(alias, "sym", None)
                if isinstance(info, VarInfo):
                    self.shared.add(info)
        inner = top and not isinstance(node, (ast.FunctionDef, ast.Lambda, ast.ClassDef))
        saved = self._in_init
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            self._in_init = getattr(node, "name", "") in ("__init__", "__post_init__")
        for child in ast.iter_child_nodes(node):
            self._scan(child, module, inner)
        self._in_init = saved

    def _use(self, info: object, ctx: ast.expr_context, top: bool) -> None:
        if isinstance(info, VarInfo):
            if isinstance(ctx, ast.Load):
                self.read.add(info)
            if not top:
                self.shared.add(info)

    def is_local_global(self, info: VarInfo) -> bool:
        """A module variable only its own top-level code uses: a local of py_init."""
        return (info.kind == "global" and info not in self.shared and not info.captured
                and isinstance(info.owner, ModuleInfo) and info.owner.is_main)

    # -- names -------------------------------------------------------------
    def speller(self, namespace: str) -> TypeSpeller:
        return TypeSpeller(self, namespace)

    def names(self) -> Names:
        return Names(self.identifiers | self.member_names | {"py"})

    def qualify(self, namespace: str, name: str, current: str, force: bool = False) -> str:
        if namespace == current and not force:
            return name
        first = namespace.split("::")[0]
        hidden = any(c.cpp_name == first for c in self.program.classes) or any(
            f"{current}::".startswith(f"{outer}::") for outer in self._inner.get(first, ()))
        return f"{'::' if hidden else ''}{namespace}::{name}"

    def is_ambiguous_type(self, cls: ClassInfo) -> bool:
        """Is the class name also a variable or function somewhere?"""
        return cls.cpp_name in self.member_names

    def error(self, message: str, node: Optional[ast.AST], module: ModuleInfo,
              hint: Optional[str] = None) -> TranslateError:
        return TranslateError(message, node, module.path, hint)


def class_has_member(cls: Optional[ClassInfo], name: str) -> bool:
    """Would an unqualified ``name`` inside a method of ``cls`` find a member?"""
    if cls is None:
        return False
    for base in cls.mro:
        if base.is_stub:
            if name in base.methods or name in base.attrs:
                return True
            continue
        infos = [*base.fields.values(), *base.class_attrs.values(), *base.methods.values()]
        if name in base.properties or any(i.cpp_name == name for i in infos):
            return True
    return False
