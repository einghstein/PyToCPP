"""functools.singledispatch and singledispatchmethod, rewritten before anything else looks at the program.

    @singledispatch                      def show_default(x, depth=0): ...
    def show(x, depth=0): ...            def show_Circle(x, depth=0): ...
                                         def show_int(x, depth=0): ...
    @show.register
    def _(x: Circle, depth=0): ...       def show(x, depth=0):
                                             if isinstance(x, Circle):
    @show.register(int)                          return show_Circle(x, depth)
    def _(x, depth=0): ...                   if isinstance(x, int):
                                                 return show_int(x, depth)
                                             return show_default(x, depth)

Python takes the function of the class nearest to the object's own, so subclasses are tested
before their bases, wherever those classes come from.  Everything has to be known here: functions
are registered at the top level of the module of the generic function, before anything there runs.

Methods work the same way, in the class of the generic method.  The new ``visit`` calls
``Visitor.visit_int(self, x)`` and not ``self.visit_int(x)``: a subclass cannot replace a
registered method by giving its own the same name.
"""
from __future__ import annotations

import ast
import builtins
import importlib
import inspect
import sys
from typing import Optional, Union

from ..errors import TranslateError
from ..model import ModuleInfo
from .decorators import _Names

_PARTS = ("register", "dispatch", "registry")


def rewrite_dispatchers(modules: list[ModuleInfo]) -> None:
    for module in modules:
        _rewrite(module, modules, "singledispatch", [(None, module.tree.body)], "functions of a module")


def rewrite_dispatch_methods(modules: list[ModuleInfo]) -> None:
    """Before the decorators of the program: `@visit.register` looks like one of them."""
    for module in modules:
        _rewrite(module, modules, "singledispatchmethod",
                 [(n, n.body) for n in module.tree.body if isinstance(n, ast.ClassDef)],
                 "methods of a class at the top level of a module")


def _rewrite(module: ModuleInfo, modules: list[ModuleInfo], member: str,
             places: list[tuple[Optional[ast.ClassDef], list[ast.stmt]]], where: str) -> None:
    names = _names_of(member, module.tree)
    if not names:
        return
    found = [(cls, body, n) for cls, body in places for n in body
             if isinstance(n, ast.FunctionDef) and any(_is(d, names) for d in n.decorator_list)]
    known = [generic for _, _, generic in found]
    for node in ast.walk(module.tree):
        if isinstance(node, ast.FunctionDef) and node not in known and any(_is(d, names) for d in node.decorator_list):
            raise _fail(module, f"{member} is supported only for {where}", node)
    for cls, body, generic in found:
        _Dispatcher(module, modules, generic, cls, body, member).run()


def _names_of(member: str, tree: ast.Module) -> set[str]:
    """How the program spells functools.<member>."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "functools" and not node.level:
            found |= {a.asname or a.name for a in node.names if a.name == member}
        elif isinstance(node, ast.Import):
            found |= {f"{a.asname or a.name}.{member}" for a in node.names if a.name == "functools"}
    return found


def _is(node: ast.expr, names: set[str]) -> bool:
    return isinstance(node, (ast.Name, ast.Attribute)) and ast.unparse(node) in names


def _fail(module: ModuleInfo, text: str, node: ast.AST, hint: str = "") -> TranslateError:
    return TranslateError(text, node, module.path, hint or "test the type with isinstance() instead")


Key = Union[ast.ClassDef, type, str]


def _of_python(text: str, tree: ast.Module) -> object:
    """What `Fraction` or `datetime.date` is, for names from Python's own library."""
    first, _, rest = text.partition(".")
    path = f"builtins.{text}" if hasattr(builtins, first) else ""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for a in node.names:
                if (a.asname or a.name) == first:
                    path = f"{node.module}.{a.name}.{rest}".rstrip(".")
        elif isinstance(node, ast.Import):
            for a in node.names:
                if (a.asname or a.name.split(".")[0]) == first:
                    path = f"{a.name if a.asname else first}.{rest}"
    parts = path.split(".")
    if parts[0] not in sys.stdlib_module_names:
        return None
    found: object = importlib.import_module(parts[0])
    for i, part in enumerate(parts[1:], 2):
        if not hasattr(found, part) and inspect.ismodule(found):
            try:
                importlib.import_module(".".join(parts[:i]))
            except ImportError:
                return None
        found = getattr(found, part, None)
    return found


class _Dispatcher:
    def __init__(self, module: ModuleInfo, modules: list[ModuleInfo], generic: ast.FunctionDef,
                 cls: Optional[ast.ClassDef], body: list[ast.stmt], member: str) -> None:
        self.module = module
        self.modules = modules
        self.generic = generic
        self.cls = cls                                        # of a method
        self.body = body
        self.member = member
        self.name = generic.name
        self.classes = [(n, m) for m in modules for n in ast.walk(m.tree) if isinstance(n, ast.ClassDef)]
        self.chosen: list[tuple[ast.expr, str, ast.FunctionDef]] = []   # class, function
        self.taken = {n.name for n in ast.walk(module.tree)
                      if isinstance(n, (ast.FunctionDef, ast.ClassDef))}

    def run(self) -> None:
        body = self.body
        if len(self.generic.decorator_list) != 1:
            raise _fail(self.module, f"other decorators next to {self.member} are not supported",
                        self.generic)
        start = body.index(self.generic)
        last = start
        for i, node in enumerate(body[start + 1:], start + 1):
            if isinstance(node, ast.FunctionDef) and self._register(node):
                last = i
        for node in body[start:last]:
            if self.cls is None and not isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)) \
                    and any(isinstance(n, ast.Call) for n in ast.walk(node)):
                raise _fail(self.module, f"code that runs before all functions of {self.name}() "
                            "are registered is not supported", node,
                            "move it below the last register")
        for module in self.modules:
            for node in ast.walk(module.tree):
                if isinstance(node, ast.Attribute) and node.attr in _PARTS and self._means_generic(node.value, module):
                    raise _fail(module, f"{self.name}.{node.attr} is supported only as a decorator "
                                + ("in the class of the method" if self.cls else "at the top level"), node)
        default = self._fresh("default")
        body.insert(last + 1, self._dispatch(default))
        self.generic.decorator_list = []
        self.generic.name = default

    def _means_generic(self, node: ast.expr, module: ModuleInfo) -> bool:
        if self.cls is not None and isinstance(node, ast.Attribute) and node.attr == self.name:
            return True                                       # self.visit, Visitor.visit
        if self.cls is not None:
            return isinstance(node, ast.Name) and node.id == self.name and any(node is n for n in ast.walk(self.cls))
        return _Names.of(module).resolve(node)[1] is self.generic

    def _register(self, node: ast.FunctionDef) -> bool:
        """Takes `@show.register` and `@show.register(int)` off a function."""
        classes: list[ast.expr] = []
        ours = [d for d in node.decorator_list if ast.unparse(d).split("(")[0] == f"{self.name}.register"]
        if not ours:
            return False
        for d in ours:
            if isinstance(d, ast.Call):
                if len(d.args) != 1 or d.keywords:
                    raise _fail(self.module, "register() takes one class here", d)
                classes.append(d.args[0])
            else:
                first = (node.args.posonlyargs + node.args.args)[self.cls is not None:][:1]
                if not first or first[0].annotation is None:
                    raise _fail(self.module, f"@{self.name}.register needs a class, or a function "
                                "whose first parameter has an annotation", node,
                                f"write @{self.name}.register(TheClass)")
                annotation = first[0].annotation
                if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
                    annotation = ast.parse(annotation.value, mode="eval").body
                classes += _members(annotation)
        node.decorator_list = [d for d in node.decorator_list if d not in ours]
        if node.name == "_" or sum(isinstance(n, ast.FunctionDef) and n.name == node.name
                                   for n in self.body) > 1:
            node.name = self._fresh(ast.unparse(classes[0]).replace(".", "_"))
        self._same_defaults(node)
        for c in classes:
            key = self._key(c, self.module)
            self.chosen = [e for e in self.chosen if self._key(e[0], self.module) != key]    # the later one wins
            self.chosen.append((c, node.name, node))
        return True

    def _fresh(self, tail: str) -> str:
        tail = "".join(c if c.isalnum() else "_" for c in tail)
        name = f"{self.name}_{tail}"
        while name in self.taken:
            name += "_"
        self.taken.add(name)
        return name

    def _same_defaults(self, node: ast.FunctionDef) -> None:
        def shape(a: ast.arguments) -> tuple:
            return (len(a.posonlyargs + a.args), [x.arg for x in a.kwonlyargs], bool(a.vararg), bool(a.kwarg),
                    [ast.dump(d) for d in a.defaults], [d and ast.dump(d) for d in a.kw_defaults])

        if shape(node.args) != shape(self.generic.args):
            raise _fail(self.module, f"the functions of {self.name}() must take the same parameters, "
                        "with the same defaults", node)

    # -- the dispatching function ------------------------------------------------
    def _key(self, node: ast.expr, module: ModuleInfo, seen: int = 0) -> Key:
        """The class an expression stands for: a class of the program, a class of Python or, at worst, its text."""
        kind, target, home = _Names.of(module).resolve(node)
        if kind == "class":
            return target
        if kind == "value" and seen < 20:                     # Number = int
            return self._key(target, home, seen + 1)
        if isinstance(node, ast.Attribute):                   # Outer.Inner
            outer = self._key(node.value, module, seen + 1) if seen < 20 else ""
            if isinstance(outer, ast.ClassDef):
                for inner in outer.body:
                    if isinstance(inner, ast.ClassDef) and inner.name == node.attr:
                        return inner
        text = ast.unparse(node)
        if text in ("None", "type(None)", "NoneType", "types.NoneType"):
            return type(None)
        found = _of_python(text.split("[")[0], module.tree)
        return found if inspect.isclass(found) else text

    def _above(self, cls: Key) -> list[Key]:
        """All classes a class is based on."""
        if inspect.isclass(cls):
            return list(cls.__mro__[1:])
        found: list[Key] = []
        if isinstance(cls, ast.ClassDef):
            home = next((m for c, m in self.classes if c is cls), self.module)
            for base in cls.bases:
                key = self._key(base.value if isinstance(base, ast.Subscript) else base, home)
                found += [k for k in (key, *self._above(key)) if not any(k is f for f in found)]
        return found

    def _ordered(self) -> list[tuple[ast.expr, str]]:
        """Subclasses first.  Two classes with a common subclass have no fixed order."""
        keys = [self._key(c, self.module) for c, _, _ in self.chosen]
        for key, (c, _, _) in zip(keys, self.chosen):
            if isinstance(key, str) and len(keys) > 1:
                raise _fail(self.module, f"it is not clear which class {key} is", c)
        aboves = [self._above(k) for k in keys]

        def is_above(a: int, b: int) -> bool:
            """Whether class ``a`` has to wait until ``b`` was tested."""
            one, other = keys[a], keys[b]
            if one is object or any(one is k for k in aboves[b]):
                return a != b
            if inspect.isclass(one) and inspect.isabstract(one):    # Iterable: also classes that do not name it
                return not inspect.isclass(other) or not inspect.isabstract(other) or issubclass(other, one)
            return False

        for a, (c, _, _) in enumerate(self.chosen):
            for b in range(a):
                if all(inspect.isclass(k) and inspect.isabstract(k) for k in (keys[a], keys[b])) \
                        and not is_above(a, b) and not is_above(b, a):
                    raise _fail(self.module, f"{self.name}() has a function for each of {ast.unparse(self.chosen[b][0])} "
                                f"and {ast.unparse(c)}, and an object can be both", c)
        for node, module in self.classes:
            if len(node.bases) > 1 and not any(node is k for k in keys):
                self._check_order(node, module, keys, is_above)
        out: list[tuple[ast.expr, str]] = []
        rest = list(range(len(keys)))
        while rest:
            entry = next((a for a in rest if not any(is_above(a, b) for b in rest if b != a)), rest[0])
            out.append(self.chosen[entry][:2])
            rest.remove(entry)
        return out

    def _check_order(self, node: ast.ClassDef, module: ModuleInfo, keys: list[Key], is_above) -> None:    # type: ignore[no-untyped-def]
        above = self._above(node)
        over = [i for i, k in enumerate(keys) if any(k is a for a in above)]
        nearest = [i for i in over if not any(is_above(i, o) for o in over if o != i)]
        if len(nearest) > 1:
            first, second = (ast.unparse(self.chosen[i][0]) for i in nearest[:2])
            raise _fail(module, f"{self.name}() has a function for each of {first} and {second}, and class "
                        f"{node.name} is both", node, f"register a function for {node.name}")

    # -- the new function ----------------------------------------------------------
    def _dispatch(self, default: str) -> ast.FunctionDef:
        args = self.generic.args
        plain = args.posonlyargs + args.args
        own = self.cls is not None                            # self comes first
        if len(plain) <= own:
            raise _fail(self.module, f"{self.name}() needs a positional parameter", self.generic)
        given = [a.arg for a in plain] + ([f"*{args.vararg.arg}"] if args.vararg else [])
        given += [f"{a.arg}={a.arg}" for a in args.kwonlyargs] + ([f"**{args.kwarg.arg}"] if args.kwarg else [])
        call = f"({', '.join(given)})"
        owner = f"{self.cls.name}." if self.cls is not None else ""
        shown = _without_annotations(args)
        while len(shown.posonlyargs) <= own:                  # Python refuses show(x=1)
            shown.posonlyargs.append(shown.args.pop(0))
        lines = [f"def {self.name}({ast.unparse(shown)}):"]
        for cls, name in self._ordered():
            text = ast.unparse(cls)
            test = f"{given[own]} is None" if text in ("None", "type(None)", "NoneType") else \
                f"isinstance({given[own]}, {text})"
            lines += [f"    if {test}:", f"        return {owner}{name}{call}"]
        lines.append(f"    return {owner}{default}{call}")
        made = ast.parse("\n".join(lines)).body[0]
        for node in ast.walk(made):
            if hasattr(node, "lineno"):
                ast.copy_location(node, self.generic)
            if isinstance(node, ast.If):
                node.const = None                             # type: ignore[attr-defined]
        return made                                           # type: ignore[return-value]


def _members(annotation: ast.expr) -> list[ast.expr]:
    """The classes of `int | str` and Union[int, str]."""
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return _members(annotation.left) + _members(annotation.right)
    if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value).endswith("Union"):
        inner = annotation.slice
        return [m for e in (inner.elts if isinstance(inner, ast.Tuple) else [inner]) for m in _members(e)]
    return [annotation]


def _without_annotations(args: ast.arguments) -> ast.arguments:
    copied = ast.parse(f"def f({ast.unparse(args)}): pass").body[0].args    # type: ignore[attr-defined]
    for a in ast.walk(copied):
        if isinstance(a, ast.arg):
            a.annotation = None
    return copied
