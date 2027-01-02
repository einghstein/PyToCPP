"""State and helpers shared by the expression and statement emitters."""
from __future__ import annotations

import ast
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Iterator, Optional

from ..errors import TranslateError
from ..model import ClassInfo, FuncInfo, ModuleInfo, VarInfo
from ..types import ANY, BOTTOM, INT, NONE, Con, InstT, Type, TypeLike, type_of
from .analysis import yields
from .context import Generator, Names
from .cpptypes import slot
from .effects import Effects, NONE_
from .support import NAMESPACE
from .writer import Ex, Writer, join_code

_KEEP = "py::keep("                         # see BaseMixin.kept()
_TEXT = re.compile(r'"(?:\\.|[^"\\])*"')
_BRACES = re.compile(r"\{([^{}]*)\}")
_HARMLESS = re.compile(r"\bpy::(?:Any|Str|truthy|is_none|len)\(")
_SUSPENDS = re.compile(r"\bco_(?:yield|await)\b")
_CHOICE = re.compile(r" \? | && | \|\| ")
_WORK = re.compile(r"[\w>\])]\(|[\[*/%^~{]|->|<<|>>| [+-] ")


def _risky_choice(code: str) -> bool:
    """Does C++ code outside of lambdas compute something only under a condition?"""
    if not _CHOICE.search(code):
        return False
    code = _TEXT.sub("0", code)
    while "{" in code:
        code, count = _BRACES.subn(lambda m: "" if ";" in m[1] else f"<{m[1]}>(0)", code)
        if not count:
            break
    return bool(_CHOICE.search(code) and _WORK.search(_HARMLESS.sub("(", code)))


@dataclass
class Frame:
    """A loop, or cleanup code that every early exit has to run."""

    kind: str                           # 'loop' or 'cleanup'
    exit_code: str = ""                 # cleanup: statement running it
    broke: Optional[str] = None         # loop with else: flag set by `break`
    label: str = ""                     # a `finally` that yields: where early exits go first
    ways: list[str] = field(default_factory=list)   # the early exits that came by: 'return', 'break', 'continue'


@dataclass
class Bindings:
    """How the variables of the current function are stored."""

    declared: set[VarInfo] = field(default_factory=set)
    flags: dict[VarInfo, str] = field(default_factory=dict)     # "is it bound?" variable


class EmitterBase:
    """Knows the current module, class, function and output position."""

    def __init__(self, gen: Generator, module: ModuleInfo, func: Optional[FuncInfo],
                 cls: Optional[ClassInfo], names: Names,
                 self_expr: str = "this") -> None:
        self.gen = gen
        self.module = module
        self.func = func
        self.cls = cls                  # class whose C++ member function this is
        self.names = names
        self.self_expr = self_expr      # 'this', or a variable holding a Ref
        self.types = gen.speller(module.cpp_namespace)
        self.out = Writer()
        self.frames: list[Frame] = []
        self.vars = Bindings()
        self.forward: set[FuncInfo] = set()     # nested functions declared as py::Func
        self.comp_names: list[str] = []         # comprehension variables in scope
        self.suspends = False                   # the C++ statement has a co_yield, see steady()

    # -- errors ------------------------------------------------------------
    def error(self, message: str, node: Optional[ast.AST],
              hint: Optional[str] = None) -> TranslateError:
        return self.gen.error(message, node, self.module, hint)

    # -- output ------------------------------------------------------------
    @contextmanager
    def capture(self) -> Iterator[Writer]:
        """Redirect statements to a separate buffer."""
        saved, self.out = self.out, Writer()
        try:
            yield self.out
        finally:
            self.out = saved

    def isolated(self, emit: Callable[[], Ex], node: ast.AST) -> Ex:
        """An operand that is only evaluated sometimes.

        Statements it needs first cannot be hoisted in front of the whole
        expression, so they go into an immediately invoked lambda.
        """
        with self.capture() as buffer:
            ex = emit()
        if not buffer.lines:
            return ex
        if yields(node):
            raise self.error("yield inside a conditional part of an expression", node,
                             "assign the yielded value to a variable first")
        last = f"{ex.code};" if ex.void else f"return {ex.code};"
        return Ex(join_code("[&] {", [*buffer.lines, *last.split("\n")], "}()"), ex.ty,
                  raw=ex.raw, native=ex.native, void=ex.void)

    def steady(self, ex: Ex) -> Ex:
        """A condition in the same C++ statement as a co_yield or co_await.

        g++ (14 and others) moves the temporaries of such a statement in front of it, also
        those of the side of `?:`, `&&` or `||` that is not chosen: `yield f(x) if c else 0`
        called f() every time.  Inside a lambda it does not."""
        if not self.suspends or _SUSPENDS.search(ex.code) or not _risky_choice(ex.code):
            return ex
        if ex.raw:
            return Ex(f"[&]() -> {self.types.slot(ex.ty)} {{ return {ex.code}; }}()", ex.ty)
        return Ex(f"[&] {{ return {ex.code}; }}()", ex.ty, void=ex.void)

    def temp(self, ex: Ex, base: str = "tmp") -> Ex:
        """Evaluate now, use later."""
        if ex.void:
            self.out.line(ex.code + ";")
            return Ex("py::None", NONE)
        name = self.names.fresh(base)
        lazy = isinstance(ex.ty, Con) and ex.ty.cls.name == "Iterator"
        if ex.ty is NONE or ex.raw or lazy or ex.code.startswith("{"):      # {"a", f()} inside a list
            kind = self.types.slot(ex.ty)
        else:
            kind = "auto"
        if ex.native:
            self.out.line(f"int {name} = {ex.code};")
            return Ex(name, INT, raw=True, native=True)
        self.out.line(f"{kind} {name} = {ex.code};")
        return Ex(name, slot(ex.ty))

    def operands(self, parts: list[tuple[Optional[ast.AST], Callable[[], Ex]]],
                 ordered: bool = False, receiver: bool = False,
                 lent: bool = False, inside: Effects = NONE_) -> list[Ex]:
        """Emit operands so that they are evaluated left to right.

        ``ordered`` says that C++ keeps the order by itself (braces, receiver before
        arguments); then only operands hoisted by later ones need a temporary.
        ``receiver`` says so of the first one only, `x` in `x.f(...)`, `x->f(...)` and
        `x[...]`: C++ finds the variable first but looks into it last, so it is also
        kept when a later operand could replace it. ``lent``: C++ evaluates in order,
        but only gets references, which are read at the end (`(self.x, self.change())`).
        ``inside`` is what the called function does while it still has such references.
        """
        if self.suspends and any(node is not None and yields(node) for node, _ in parts[1:]):
            ordered = receiver = False                        # not in g++, once there is a co_yield
        done: list[tuple[Effects, Ex, list[str]]] = []
        for node, emit in parts:
            with self.capture() as buffer:
                ex = emit()
            done.append((self.gen.effects.of(node) if node is not None else NONE_,
                         ex, buffer.lines))
        first = [bool(lines) for _, _, lines in done]         # evaluated before the expression
        saved = [False] * len(done)
        for i in range(len(done) - 1, -1, -1):
            effects, ex, _ = done[i]
            node, target = parts[i][0], receiver and i == 0
            early = any(effects.conflicts(done[k][0]) and (first[k] or not (ordered or target))
                        for k in range(i + 1, len(done)))
            if (target or lent) and not early and node is not None:
                place = self.gen.effects.lent(node)
                if any(place.disturbed_by(other, getattr(node, "ty", None)) for other, _, _ in done[i + 1:]):
                    early = not ex.code.endswith("->")
                    done[i] = (effects, ex if early else self.kept(ex), done[i][2])
            if early and ex.code not in ("", "this->"):       # self is always the same object
                saved[i] = first[i] = True
        out: list[Ex] = []
        for (_, ex, lines), early, (node, _) in zip(done, saved, parts):
            self.out.extend(lines)
            if not early and inside.writes and node is not None and not ex.void \
                    and self.gen.effects.lent(node).disturbed_by(inside, getattr(node, "ty", None)) and not ex.code.endswith("->"):
                ex = Ex(f"{_KEEP}{ex.code})", ex.ty, raw=ex.raw, native=ex.native)
            if early and ex.code.endswith("->"):              # see method_receiver()
                code = ex.held or ex.code[:-2]                # the temporary holds it, too
                out.append(Ex(self.temp(Ex(code, ex.ty)).code + "->", ex.ty))
            else:
                out.append(self.temp(ex) if early else ex)
        return out

    @staticmethod
    def kept(target: Ex) -> Ex:
        """``x->`` as ``py::keep(x)->``, see method_receiver()."""
        if target.code in ("", "this->") or target.held:
            return target
        return Ex(f"{_KEEP}{target.code[:-2]})->", target.ty, held=target.code[:-2])

    # -- types -------------------------------------------------------------
    def ty(self, node: ast.expr) -> Type:
        ty = getattr(node, "ty", None)
        if ty is None:
            raise self.error("internal: expression without an inferred type "
                             f"({type(node).__name__})", node)
        return ANY if ty is BOTTOM else type_of(ty)

    def support(self, name: str) -> str:
        """A helper the generated file defines itself (support.py)."""
        self.gen.support.add(name)
        return f"{NAMESPACE}::{name}"

    def user_class(self, t: TypeLike) -> Optional[ClassInfo]:
        t = type_of(t)
        return t.cls if isinstance(t, InstT) else None

    def class_ref(self, cls) -> str:
        return self.types.class_name(cls)

    def is_generator(self) -> bool:
        return self.func is not None and self.func.is_generator
