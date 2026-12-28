"""Finds out what every name stands for and where the variable lives."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import singledispatchmethod
from typing import Optional

from . import nodes as n
from .source import NameProblem, Source, Span


@dataclass
class Scope:
    """The names of one block."""

    owner: Optional[n.Function]         # None: the file itself
    outer: Optional[Scope] = None
    names: dict[str, n.Variable] = field(default_factory=dict)

    def chain(self) -> Iterator[Scope]:
        scope: Optional[Scope] = self
        while scope is not None:
            yield scope
            scope = scope.outer


@dataclass(order=True, frozen=True)
class Warning_:
    span: Span
    message: str


class Resolver:
    def __init__(self, source: Source, natives: Iterable[str], known: Optional[dict[str, n.Variable]] = None) -> None:
        self.source = source
        self.natives = frozenset(natives)
        self.scope = Scope(None)
        if known:
            self.scope.names.update(known)
        self.functions: list[n.Function] = []
        self.warnings: list[Warning_] = []
        self.main_slots = 0

    def fail(self, message: str, span: Span, hint: str = "") -> NameProblem:
        return NameProblem(message, span, self.source, hint)

    # -- scopes ---------------------------------------------------------------
    @contextmanager
    def inside(self, block: Optional[n.Block] = None) -> Iterator[Scope]:
        outer = self.scope
        self.scope = Scope(self.functions[-1] if self.functions else None, outer)
        try:
            yield self.scope
        finally:
            if block is not None:
                block.variables = list(self.scope.names.values())
            for variable in self.scope.names.values():
                if not variable.reads and variable.kind in ("let", "const", "fn") and not variable.name.startswith("_"):
                    self.warnings.append(Warning_(variable.span, f"'{variable.name}' is never used"))
            self.scope = outer

    def declare(self, name: str, kind: str, span: Span) -> n.Variable:
        scope = self.scope
        if name in scope.names and not (scope.outer is None and name.startswith("_")):
            line, _ = self.source.position(scope.names[name].span.start)
            raise self.fail(f"'{name}' already exists here", span, f"it was made in line {line}")
        variable = n.Variable(name, kind, span, is_global=scope.outer is None)
        if not variable.is_global:
            if self.functions:
                variable.slot = self.functions[-1].slots
                self.functions[-1].slots += 1
            else:
                variable.slot = self.main_slots
                self.main_slots += 1
        scope.names[name] = variable
        return variable

    def find(self, name: n.Name, write: bool = False) -> None:
        for scope in self.scope.chain():
            if (variable := scope.names.get(name.name)) is not None:
                break
        else:
            if name.name in self.natives and not write:
                return                                        # name.variable stays None
            known = {k for scope in self.scope.chain() for k in scope.names} | self.natives
            close = get_close_matches(name.name, sorted(known), 1)
            raise self.fail(f"'{name.name}' is not defined", name.span, f"did you mean '{close[0]}'?" if close else "")
        name.variable = variable
        if write:
            variable.writes += 1
            if variable.fixed:
                raise self.fail(f"'{variable.name}' cannot be changed", name.span, "make it with 'let'" if variable.kind == "const" else "")
        else:
            variable.reads += 1
        if not variable.is_global and scope.owner is not (self.functions[-1] if self.functions else None):
            variable.captured = True
            for function in reversed(self.functions):         # every function on the way hands it on
                if function is scope.owner:
                    break
                if all(variable is not c for c in function.captures):
                    function.captures.append(variable)

    # -- the tree -------------------------------------------------------------
    def program(self, block: n.Block) -> None:
        self.hoist(block.body)
        for stmt in block.body:
            self.visit(stmt)

    def hoist(self, body: list[n.Stmt]) -> None:
        """Functions and records can be used before the line that makes them."""
        for stmt in body:
            match stmt:
                case n.Define(name=name):
                    name.variable = self.declare(name.name, "fn", name.span)
                case n.RecordType(name=name):
                    name.variable = self.declare(name.name, "record", name.span)

    @singledispatchmethod
    def visit(self, node: n.Node) -> None:
        raise NotImplementedError(type(node).__name__)

    @visit.register
    def _(self, node: n.Block) -> None:
        with self.inside(node):
            self.hoist(node.body)
            gone: Optional[n.Stmt] = None
            for stmt in node.body:
                if gone is not None:
                    self.warnings.append(Warning_(stmt.span, "this is never reached"))
                    gone = None
                self.visit(stmt)
                if isinstance(stmt, (n.Return, n.Leave, n.Throw)):
                    gone = stmt

    @visit.register
    def _(self, node: n.Literal) -> None:
        pass

    @visit.register
    def _(self, node: n.Name) -> None:
        self.find(node)

    @visit.register
    def _(self, node: n.Template) -> None:
        self.each(node.parts)

    @visit.register
    def _(self, node: n.ListOf) -> None:
        self.each(node.items)

    @visit.register
    def _(self, node: n.MapOf) -> None:
        for key, value in node.pairs:
            self.each((key, value))

    @visit.register
    def _(self, node: n.RangeOf) -> None:
        self.each((node.low, node.high))

    @visit.register
    def _(self, node: n.Unary) -> None:
        self.visit(node.operand)

    @visit.register(n.Binary)
    @visit.register(n.Logical)
    def _(self, node: n.Binary | n.Logical) -> None:
        self.each((node.left, node.right))

    @visit.register
    def _(self, node: n.Choice) -> None:
        self.each((node.test, node.yes, node.no))

    @visit.register
    def _(self, node: n.Call) -> None:
        self.visit(node.callee)
        self.each(node.args)

    @visit.register
    def _(self, node: n.Index) -> None:
        self.each((node.target, node.index))

    @visit.register
    def _(self, node: n.Field) -> None:
        self.visit(node.target)

    @visit.register
    def _(self, node: n.Function) -> None:
        self.each(p.default for p in node.params if p.default is not None)
        self.function(node)

    def function(self, node: n.Function, method: bool = False) -> None:
        self.functions.append(node)
        with self.inside():
            if method:
                self.declare("self", "const", node.span).reads = 1
            for param in node.params:
                param.variable = self.declare(param.name, "parameter", param.span)
            self.visit(node.body)
        self.functions.pop()

    @visit.register
    def _(self, node: n.Let) -> None:
        self.visit(node.value)
        for name in node.names:
            name.variable = self.declare(name.name, "const" if node.constant else "let", name.span)

    @visit.register
    def _(self, node: n.Assign) -> None:
        self.visit(node.value)
        if isinstance(node.target, n.Name):
            self.find(node.target, write=True)
        else:
            self.visit(node.target)

    @visit.register(n.Do)
    @visit.register(n.Throw)
    def _(self, node: n.Do | n.Throw) -> None:
        self.visit(node.value)
        if isinstance(node, n.Do) and isinstance(node.value, (n.Literal, n.Binary, n.Name)) and self.functions:
            self.warnings.append(Warning_(node.span, "this value is not used"))

    @visit.register
    def _(self, node: n.If) -> None:
        for test, block in node.branches:
            self.visit(test)
            self.visit(block)
        if node.otherwise is not None:
            self.visit(node.otherwise)

    @visit.register
    def _(self, node: n.While) -> None:
        self.visit(node.test)
        self.visit(node.body)

    @visit.register
    def _(self, node: n.For) -> None:
        self.visit(node.items)
        with self.inside():
            for name in node.names:
                name.variable = self.declare(name.name, "loop", name.span)
            self.visit(node.body)

    @visit.register
    def _(self, node: n.Define) -> None:
        self.visit(node.function)

    @visit.register
    def _(self, node: n.RecordType) -> None:
        self.each(f.default for f in node.fields if f.default is not None)
        for method in node.methods:
            self.each(p.default for p in method.params if p.default is not None)
            self.function(method, method=True)

    @visit.register
    def _(self, node: n.Import) -> None:
        node.name.variable = self.declare(node.name.name, "import", node.name.span)

    @visit.register
    def _(self, node: n.Return) -> None:
        if node.value is not None:
            self.visit(node.value)

    @visit.register
    def _(self, node: n.Leave) -> None:
        pass

    @visit.register
    def _(self, node: n.Try) -> None:
        self.visit(node.body)
        with self.inside():
            node.name.variable = self.declare(node.name.name, "catch", node.name.span)
            self.visit(node.handler)

    def each(self, nodes: Iterable[n.Node]) -> None:
        for node in nodes:
            self.visit(node)
