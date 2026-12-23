"""State and helpers shared by the expression and statement emitters."""
from __future__ import annotations

import ast
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Iterator, Optional

from ..errors import TranslateError
from ..model import ClassInfo, FuncInfo, ModuleInfo, VarInfo
from ..types import ANY, BOTTOM, NONE, Con, InstT, Type, TypeLike, type_of
from .context import Generator, Names
from .cpptypes import slot
from .effects import Effects, NONE_
from .support import NAMESPACE
from .writer import Ex, Writer, join_code


@dataclass
class Frame:
    """A loop, or cleanup code that every early exit has to run."""

    kind: str                           # 'loop' or 'cleanup'
    exit_code: str = ""                 # cleanup: statement running it
    broke: Optional[str] = None         # loop with else: flag set by `break`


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
        if any("co_yield" in l or "co_await" in l for l in [*buffer.lines, ex.code]):
            raise self.error("yield inside a conditional part of an expression", node,
                             "assign the yielded value to a variable first")
        last = f"{ex.code};" if ex.void else f"return {ex.code};"
        return Ex(join_code("[&] {", [*buffer.lines, *last.split("\n")], "}()"), ex.ty,
                  raw=ex.raw, void=ex.void)

    def temp(self, ex: Ex, base: str = "tmp") -> Ex:
        """Evaluate now, use later."""
        if ex.void:
            self.out.line(ex.code + ";")
            return Ex("py::None", NONE)
        name = self.names.fresh(base)
        lazy = isinstance(ex.ty, Con) and ex.ty.cls.name == "Iterator"
        if ex.ty is NONE or ex.raw or lazy:
            kind = self.types.slot(ex.ty)
        else:
            kind = "auto"
        self.out.line(f"{kind} {name} = {ex.code};")
        return Ex(name, slot(ex.ty))

    def operands(self, parts: list[tuple[Optional[ast.AST], Callable[[], Ex]]],
                 ordered: bool = False) -> list[Ex]:
        """Emit operands so that they are evaluated left to right.

        ``ordered`` says that C++ keeps the order by itself (braces, receiver before
        arguments); then only operands hoisted by later ones need a temporary.
        """
        done: list[tuple[Effects, Ex, list[str]]] = []
        for node, emit in parts:
            with self.capture() as buffer:
                ex = emit()
            done.append((self.gen.effects.of(node) if node is not None else NONE_,
                         ex, buffer.lines))
        out: list[Ex] = []
        for i, (effects, ex, lines) in enumerate(done):
            self.out.extend(lines)
            early = any(effects.conflicts(other) and (hoisted or not ordered)
                        for other, _, hoisted in done[i + 1:])
            out.append(self.temp(ex) if early else ex)
        return out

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
