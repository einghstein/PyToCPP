"""Turns expressions into Python functions that take a row."""
from __future__ import annotations

import operator
import re
from functools import lru_cache
from typing import Callable, Iterable, Optional, Sequence

from . import nodes as n
from .errors import SchemaError, TypeMismatchError
from .functions import AGGREGATES, FUNCTIONS
from .values import Row, Value, compare, type_name

Evaluator = Callable[[Row], Value]

COMPARISONS: dict[str, Callable[[int, int], bool]] = {
    "=": operator.eq, "<>": operator.ne,
    "<": operator.lt, "<=": operator.le,
    ">": operator.gt, ">=": operator.ge,
}


class Scope:
    """Which column of a row a name means."""

    def __init__(self, columns: Iterable[tuple[Optional[str], str]]):
        self.columns = list(columns)
        self.known: dict[n.Expression, int] = {}      # results of aggregates and grouping

    def __add__(self, other: Scope) -> Scope:
        return Scope(self.columns + other.columns)

    def __len__(self) -> int:
        return len(self.columns)

    def find(self, ref: n.ColumnRef) -> int:
        matches = [i for i, (table, name) in enumerate(self.columns)
                   if name == ref.name and ref.table in (None, table)]
        if not matches:
            raise SchemaError(f"no such column: {ref}")
        if len(matches) > 1:
            raise SchemaError(f"ambiguous column: {ref}")
        return matches[0]

    def can_resolve(self, expression: n.Expression) -> bool:
        try:
            for part in expression.walk():
                if isinstance(part, n.ColumnRef):
                    self.find(part)
        except SchemaError:
            return False
        return True


@lru_cache(maxsize=256)
def like_pattern(pattern: str) -> re.Pattern[str]:
    regex = "".join({"%": ".*", "_": "."}.get(c, re.escape(c)) for c in pattern)
    return re.compile(regex, re.IGNORECASE | re.DOTALL)


def is_aggregate(expression: n.Expression) -> bool:
    return isinstance(expression, n.Call) and expression.name in AGGREGATES


def find_aggregates(expressions: Iterable[n.Expression]) -> list[n.Call]:
    """Every different aggregate call, in the order of appearance."""
    found: dict[n.Call, None] = {}
    for expression in expressions:
        for part in expression.walk():
            if isinstance(part, n.Call) and is_aggregate(part):
                found.setdefault(part)
    return list(found)


def truth(value: Value) -> Optional[bool]:
    if value is None or isinstance(value, bool):
        return value
    raise TypeMismatchError(f"a condition must be TRUE or FALSE, not {type_name(value)}")


def _arithmetic(symbol: str, left: Value, right: Value) -> Value:
    if left is None or right is None:
        return None
    if symbol == "||":
        return f"{left}{right}"
    for side in (left, right):
        if isinstance(side, bool) or not isinstance(side, (int, float)):
            raise TypeMismatchError(f"{symbol} needs numbers, not {type_name(side)}")
    if symbol in "/%" and right == 0:
        return None
    match symbol:
        case "+":
            return left + right
        case "-":
            return left - right
        case "*":
            return left * right
        case "/":
            if isinstance(left, int) and isinstance(right, int) and left % right == 0:
                return left // right
            return left / right
        case "%":
            return left % right
        case _:
            raise SchemaError(f"unknown operator {symbol}")


def compile_expression(expression: n.Expression, scope: Scope) -> Evaluator:
    if (known := scope.known.get(expression)) is not None:
        return operator.itemgetter(known)
    match expression:
        case n.Literal(value):
            return lambda row: value
        case n.ColumnRef():
            position = scope.find(expression)
            return lambda row: row[position]
        case n.Unary("NOT", operand):
            inner = compile_expression(operand, scope)

            def negate(row: Row) -> Value:
                value = truth(inner(row))
                return None if value is None else not value
            return negate
        case n.Unary("-", operand):
            inner = compile_expression(operand, scope)
            return lambda row: _arithmetic("-", 0, inner(row))
        case n.Binary("AND" | "OR" as symbol, left, right):
            return _compile_logic(symbol, compile_expression(left, scope), compile_expression(right, scope))
        case n.Binary(symbol, left, right):
            return _compile_binary(symbol, compile_expression(left, scope), compile_expression(right, scope))
        case n.IsNull(operand, negated):
            inner = compile_expression(operand, scope)
            return lambda row: (inner(row) is None) != negated
        case n.InList(operand, options, negated):
            inner = compile_expression(operand, scope)
            choices = [compile_expression(option, scope) for option in options]
            return lambda row: _in_list(inner(row), (choice(row) for choice in choices), negated)
        case n.Case(branches, otherwise):
            tests = [(compile_expression(a, scope), compile_expression(b, scope)) for a, b in branches]
            last = compile_expression(otherwise, scope) if otherwise else None

            def choose(row: Row) -> Value:
                for test, value in tests:
                    if truth(test(row)):
                        return value(row)
                return last(row) if last else None
            return choose
        case n.Call(name=name):
            return _compile_call(expression, scope)
        case n.Star():
            raise SchemaError("* is only allowed in SELECT and COUNT")
    raise SchemaError(f"cannot evaluate {expression}")


def _compile_logic(symbol: str, left: Evaluator, right: Evaluator) -> Evaluator:
    decisive = symbol == "OR"              # TRUE decides an OR, FALSE decides an AND

    def evaluate(row: Row) -> Value:
        a = truth(left(row))
        if a is decisive:
            return decisive
        b = truth(right(row))
        if b is decisive:
            return decisive
        return None if a is None or b is None else not decisive
    return evaluate


def _compile_binary(symbol: str, left: Evaluator, right: Evaluator) -> Evaluator:
    if symbol == "LIKE":
        def like(row: Row) -> Value:
            text, pattern = left(row), right(row)
            if text is None or pattern is None:
                return None
            return like_pattern(str(pattern)).fullmatch(str(text)) is not None
        return like
    if test := COMPARISONS.get(symbol):
        def check(row: Row) -> Value:
            order = compare(left(row), right(row))
            return None if order is None else test(order, 0)
        return check
    return lambda row: _arithmetic(symbol, left(row), right(row))


def _in_list(value: Value, options: Iterable[Value], negated: bool) -> Optional[bool]:
    if value is None:
        return None
    unknown = False
    for option in options:
        order = compare(value, option)
        if order == 0:
            return not negated
        unknown = unknown or order is None
    return None if unknown else negated


def _compile_call(call: n.Call, scope: Scope) -> Evaluator:
    if call.name in AGGREGATES:
        raise SchemaError(f"{call} is not allowed here")
    function = FUNCTIONS.get(call.name)
    if function is None:
        raise SchemaError(f"no such function: {call.name}")
    function.check_count(len(call.arguments))
    arguments = [compile_expression(argument, scope) for argument in call.arguments]

    def run(row: Row) -> Value:
        values = [argument(row) for argument in arguments]
        if not function.takes_null and any(value is None for value in values):
            return None
        try:
            return function.code(*values)
        except (TypeError, AttributeError) as problem:
            if isinstance(problem, TypeMismatchError):
                raise
            kinds = ", ".join(type_name(value) for value in values)
            raise TypeMismatchError(f"{call.name}() does not work with ({kinds})") from problem
    return run


def split_and(expression: Optional[n.Expression]) -> list[n.Expression]:
    """a AND b AND c -> [a, b, c]"""
    if expression is None:
        return []
    if isinstance(expression, n.Binary) and expression.operator == "AND":
        return split_and(expression.left) + split_and(expression.right)
    return [expression]


def join_and(parts: Sequence[n.Expression]) -> Optional[n.Expression]:
    whole = None
    for part in parts:
        whole = part if whole is None else n.Binary("AND", whole, part)
    return whole
