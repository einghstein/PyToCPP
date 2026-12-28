"""The syntax tree."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .source import Span


@dataclass(eq=False)
class Variable:
    """What a name stands for; the resolver makes these."""

    name: str
    kind: str                       # "let", "const", "fn", "parameter", "loop", "record", "import", "catch"
    span: Span
    is_global: bool = False
    slot: int = -1
    captured: bool = False          # used by an inner function: lives in a cell
    reads: int = 0
    writes: int = 0

    @property
    def fixed(self) -> bool:
        return self.kind not in ("let", "parameter", "loop")


@dataclass(eq=False)
class Node:
    span: Span


@dataclass(eq=False)
class Expr(Node):
    pass


@dataclass(eq=False)
class Stmt(Node):
    pass


# -- expressions --------------------------------------------------------------
@dataclass(eq=False)
class Literal(Expr):
    value: Any


@dataclass(eq=False)
class Name(Expr):
    name: str
    variable: Optional[Variable] = None


@dataclass(eq=False)
class Template(Expr):
    parts: list[Expr]


@dataclass(eq=False)
class ListOf(Expr):
    items: list[Expr]


@dataclass(eq=False)
class MapOf(Expr):
    pairs: list[tuple[Expr, Expr]]


@dataclass(eq=False)
class RangeOf(Expr):
    low: Expr
    high: Expr
    inclusive: bool


@dataclass(eq=False)
class Unary(Expr):
    op: str
    operand: Expr


@dataclass(eq=False)
class Binary(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass(eq=False)
class Logical(Expr):
    op: str                         # "and" or "or"
    left: Expr
    right: Expr


@dataclass(eq=False)
class Choice(Expr):
    test: Expr
    yes: Expr
    no: Expr


@dataclass(eq=False)
class Call(Expr):
    callee: Expr
    args: list[Expr]
    piped: bool = False             # written as args[0] |> callee(...)


@dataclass(eq=False)
class Index(Expr):
    target: Expr
    index: Expr


@dataclass(eq=False)
class Field(Expr):
    target: Expr
    name: str


@dataclass(eq=False)
class Parameter:
    name: str
    span: Span
    default: Optional[Expr] = None
    variable: Optional[Variable] = None


@dataclass(eq=False)
class Function(Expr):
    name: str
    params: list[Parameter]
    body: Block
    short: bool = False             # fn(x) => x + 1
    slots: int = 0
    captures: list[Variable] = field(default_factory=list)


# -- statements ---------------------------------------------------------------
@dataclass(eq=False)
class Block(Stmt):
    body: list[Stmt]
    variables: list[Variable] = field(default_factory=list)


@dataclass(eq=False)
class Let(Stmt):
    names: list[Name]
    value: Expr
    constant: bool = False


@dataclass(eq=False)
class Assign(Stmt):
    target: Expr
    op: str                         # "" for a plain "="
    value: Expr


@dataclass(eq=False)
class Do(Stmt):
    value: Expr


@dataclass(eq=False)
class If(Stmt):
    branches: list[tuple[Expr, Block]]
    otherwise: Optional[Block] = None


@dataclass(eq=False)
class While(Stmt):
    test: Expr
    body: Block


@dataclass(eq=False)
class For(Stmt):
    names: list[Name]
    items: Expr
    body: Block


@dataclass(eq=False)
class Define(Stmt):
    name: Name
    function: Function


@dataclass(eq=False)
class RecordType(Stmt):
    name: Name
    fields: list[Parameter]
    methods: list[Function]


@dataclass(eq=False)
class Import(Stmt):
    path: str
    name: Name


@dataclass(eq=False)
class Return(Stmt):
    value: Optional[Expr] = None


@dataclass(eq=False)
class Leave(Stmt):
    word: str                       # "break" or "continue"


@dataclass(eq=False)
class Throw(Stmt):
    value: Expr


@dataclass(eq=False)
class Try(Stmt):
    body: Block
    name: Name
    handler: Block
