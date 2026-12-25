"""The syntax tree of expressions and statements."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .values import ColumnType, Value, show


class Expression:
    """Base class; ``str()`` gives SQL again."""

    def children(self) -> list[Expression]:
        return []

    def walk(self):
        yield self
        for child in self.children():
            yield from child.walk()


@dataclass(frozen=True)
class Literal(Expression):
    value: Value

    def __str__(self) -> str:
        return show(self.value)


@dataclass(frozen=True)
class ColumnRef(Expression):
    name: str
    table: Optional[str] = None

    def __str__(self) -> str:
        return f"{self.table}.{self.name}" if self.table else self.name


@dataclass(frozen=True)
class Star(Expression):
    table: Optional[str] = None

    def __str__(self) -> str:
        return f"{self.table}.*" if self.table else "*"


@dataclass(frozen=True)
class Unary(Expression):
    operator: str
    operand: Expression

    def children(self) -> list[Expression]:
        return [self.operand]

    def __str__(self) -> str:
        space = " " if self.operator.isalpha() else ""
        return f"{self.operator}{space}{self.operand}"


@dataclass(frozen=True)
class Binary(Expression):
    operator: str
    left: Expression
    right: Expression

    def children(self) -> list[Expression]:
        return [self.left, self.right]

    def __str__(self) -> str:
        return f"({self.left} {self.operator} {self.right})"


@dataclass(frozen=True)
class IsNull(Expression):
    operand: Expression
    negated: bool = False

    def children(self) -> list[Expression]:
        return [self.operand]

    def __str__(self) -> str:
        return f"{self.operand} IS {'NOT ' if self.negated else ''}NULL"


@dataclass(frozen=True)
class InList(Expression):
    operand: Expression
    options: tuple[Expression, ...]
    negated: bool = False

    def children(self) -> list[Expression]:
        return [self.operand, *self.options]

    def __str__(self) -> str:
        options = ", ".join(map(str, self.options))
        return f"{self.operand} {'NOT ' if self.negated else ''}IN ({options})"


@dataclass(frozen=True)
class Call(Expression):
    name: str
    arguments: tuple[Expression, ...]
    distinct: bool = False

    def children(self) -> list[Expression]:
        return list(self.arguments)

    def __str__(self) -> str:
        inside = ", ".join(str(a) for a in self.arguments)
        return f"{self.name}({'DISTINCT ' if self.distinct else ''}{inside})"


@dataclass(frozen=True)
class Case(Expression):
    branches: tuple[tuple[Expression, Expression], ...]
    otherwise: Optional[Expression] = None

    def children(self) -> list[Expression]:
        parts = [part for branch in self.branches for part in branch]
        if self.otherwise is not None:
            parts.append(self.otherwise)
        return parts

    def __str__(self) -> str:
        middle = " ".join(f"WHEN {test} THEN {value}" for test, value in self.branches)
        last = f" ELSE {self.otherwise}" if self.otherwise else ""
        return f"CASE {middle}{last} END"


# -- statements ----------------------------------------------------------------
class Statement:
    pass


@dataclass
class ColumnDef:
    name: str
    type: ColumnType
    not_null: bool = False
    unique: bool = False
    primary_key: bool = False
    default: Value = None


@dataclass
class CreateTable(Statement):
    name: str
    columns: list[ColumnDef]
    if_not_exists: bool = False


@dataclass
class DropTable(Statement):
    name: str
    if_exists: bool = False


@dataclass
class CreateIndex(Statement):
    name: str
    table: str
    column: str
    unique: bool = False


@dataclass
class Insert(Statement):
    table: str
    columns: list[str]
    rows: list[list[Expression]]


@dataclass
class Update(Statement):
    table: str
    changes: dict[str, Expression]
    where: Optional[Expression] = None


@dataclass
class Delete(Statement):
    table: str
    where: Optional[Expression] = None


@dataclass
class SelectItem:
    expression: Expression
    alias: Optional[str] = None

    @property
    def title(self) -> str:
        if self.alias:
            return self.alias
        if isinstance(self.expression, ColumnRef):
            return self.expression.name
        return str(self.expression)


@dataclass
class TableRef:
    name: str
    alias: str


@dataclass
class Join:
    kind: str
    table: TableRef
    condition: Optional[Expression]


@dataclass
class OrderItem:
    expression: Expression
    descending: bool = False


@dataclass
class Select(Statement):
    items: list[SelectItem]
    source: Optional[TableRef] = None
    joins: list[Join] = field(default_factory=list)
    where: Optional[Expression] = None
    group_by: list[Expression] = field(default_factory=list)
    having: Optional[Expression] = None
    order_by: list[OrderItem] = field(default_factory=list)
    limit: Optional[int] = None
    offset: int = 0
    distinct: bool = False


@dataclass
class Explain(Statement):
    query: Select


@dataclass
class Transaction(Statement):
    action: str
