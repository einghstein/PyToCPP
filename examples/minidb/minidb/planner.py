"""Turns a SELECT into a tree of plan steps, each of which produces rows."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from functools import cmp_to_key
from itertools import islice
from typing import Iterator, Optional

from . import nodes as n
from .errors import SchemaError
from .expressions import (Evaluator, Scope, compile_expression, find_aggregates, join_and,
                          split_and, truth)
from .functions import AGGREGATES
from .table import Index, Table
from .values import Row, Value, compare, sort_key


class Plan(ABC):
    """One step. ``rows()`` can be called again and starts from the beginning."""

    def __init__(self, scope: Scope, *inputs: Plan):
        self.scope = scope
        self.inputs = inputs

    @abstractmethod
    def rows(self) -> Iterator[Row]:
        raise NotImplementedError

    @abstractmethod
    def describe(self) -> str: ...

    def explain(self, depth: int = 0) -> Iterator[str]:
        yield "  " * depth + ("-> " if depth else "") + self.describe()
        for step in self.inputs:
            yield from step.explain(depth + 1)


class OneRow(Plan):
    """SELECT without FROM."""

    def __init__(self):
        super().__init__(Scope([]))

    def rows(self):
        yield ()

    def describe(self):
        return "One row"


class TableScan(Plan):
    def __init__(self, table: Table, alias: str):
        super().__init__(Scope((alias, column.name) for column in table.columns))
        self.table = table
        self.alias = alias

    def rows(self):
        for _, row in self.table.scan():
            yield row

    def describe(self):
        name = self.table.name
        return f"Scan {name}" + (f" as {self.alias}" if self.alias != name else "")


class IndexScan(TableScan):
    """Reads only the rows whose indexed column lies in a range."""

    def __init__(self, table: Table, alias: str, index: Index, symbol: str, value: Value):
        super().__init__(table, alias)
        self.index = index
        self.symbol = symbol
        self.value = value

    def rows(self):
        key = sort_key(self.value)
        first, last = (key[0],), (key[0] + 1,)
        ranges = {
            "=": (key, key, True, True),
            "<": (None, key, True, False),
            "<=": (None, key, True, True),
            ">": (key, None, False, True),
            ">=": (key, None, True, True),
        }
        low, high, include_low, include_high = ranges[self.symbol]
        for number in self.index.search(low, high, include_low, include_high):
            yield self.table.rows[number]

    def describe(self):
        column = self.table.columns[self.index.column].name
        shown = n.Binary(self.symbol, n.ColumnRef(column), n.Literal(self.value))
        return f"Search {self.table.name} by {self.index.name} {shown}"


class Filter(Plan):
    def __init__(self, source: Plan, condition: n.Expression):
        super().__init__(source.scope, source)
        self.condition = condition
        self.test = compile_expression(condition, source.scope)

    def rows(self):
        return (row for row in self.inputs[0].rows() if truth(self.test(row)))

    def describe(self):
        return f"Filter {self.condition}"


class NestedLoop(Plan):
    def __init__(self, left: Plan, right: Plan, condition: Optional[n.Expression], keep_left: bool):
        super().__init__(left.scope + right.scope, left, right)
        self.condition = condition
        self.keep_left = keep_left
        self.test = compile_expression(condition, self.scope) if condition else None

    def rows(self):
        left, right = self.inputs
        inner = list(right.rows())
        blanks = (None,) * len(right.scope)
        for a in left.rows():
            found = False
            for b in inner:
                row = a + b
                if self.test is None or truth(self.test(row)):
                    found = True
                    yield row
            if self.keep_left and not found:
                yield a + blanks

    def describe(self):
        kind = "Left loop" if self.keep_left else "Loop"
        return f"{kind} on {self.condition}" if self.condition else "Cross product"


class HashJoin(Plan):
    def __init__(self, left: Plan, right: Plan, left_key: n.Expression, right_key: n.Expression,
                 rest: Optional[n.Expression], keep_left: bool):
        super().__init__(left.scope + right.scope, left, right)
        self.keys = (left_key, right_key)
        self.left_key = compile_expression(left_key, left.scope)
        self.right_key = compile_expression(right_key, right.scope)
        self.rest = compile_expression(rest, self.scope) if rest is not None else None
        self.keep_left = keep_left

    def rows(self):
        left, right = self.inputs
        buckets: defaultdict[Value, list[Row]] = defaultdict(list)
        for row in right.rows():
            key = self.right_key(row)
            if key is not None:
                buckets[key].append(row)
        blanks = (None,) * len(right.scope)
        for a in left.rows():
            matches = [a + b for b in buckets.get(self.left_key(a), ())]
            if self.rest is not None:
                matches = [row for row in matches if truth(self.rest(row))]
            if not matches and self.keep_left:
                matches.append(a + blanks)
            yield from matches

    def describe(self):
        return f"{'Left hash' if self.keep_left else 'Hash'} join on {self.keys[0]} = {self.keys[1]}"


class GroupBy(Plan):
    """Rows of the result: the grouping values, then the aggregates."""

    def __init__(self, source: Plan, keys: list[n.Expression], calls: list[n.Call]):
        super().__init__(Scope([(None, "")] * (len(keys) + len(calls))), source)
        self.keys = keys
        self.calls = calls
        for i, expression in enumerate([*keys, *calls]):
            self.scope.known[expression] = i
        self.key_code = [compile_expression(key, source.scope) for key in keys]
        self.arguments: list[Optional[Evaluator]] = []
        for call in calls:
            if len(call.arguments) != 1:
                raise SchemaError(f"{call.name}() takes one argument")
            argument, = call.arguments
            if isinstance(argument, n.Star):
                if call.name != "count":
                    raise SchemaError(f"{call.name}(*) makes no sense")
                self.arguments.append(None)
            else:
                self.arguments.append(compile_expression(argument, source.scope))

    def rows(self):
        groups = {}
        seen = defaultdict(set)
        if not self.keys:
            groups[()] = [AGGREGATES[call.name]() for call in self.calls]
        for row in self.inputs[0].rows():
            key = tuple(code(row) for code in self.key_code)
            if key not in groups:
                groups[key] = [AGGREGATES[call.name]() for call in self.calls]
            for i, (call, argument, state) in enumerate(zip(self.calls, self.arguments, groups[key])):
                value = argument(row) if argument else True
                if value is None:
                    continue
                if call.distinct:
                    if value in seen[key, i]:
                        continue
                    seen[key, i].add(value)
                state.add(value)
        for key, states in groups.items():
            yield key + tuple(state.result() for state in states)

    def describe(self):
        calls = ", ".join(map(str, self.calls))
        if not self.keys:
            return f"Aggregate {calls}"
        return f"Group by {', '.join(map(str, self.keys))}" + (f" computing {calls}" if calls else "")


class Project(Plan):
    """Computes the output columns; with ``extra`` sort values behind them."""

    def __init__(self, source: Plan, items: list[n.SelectItem], extra: list[n.Expression]):
        super().__init__(Scope((None, item.title) for item in items), source)
        self.items = items
        self.width = len(items)
        self.code = [compile_expression(item.expression, source.scope) for item in items]
        self.code += [compile_expression(expression, source.scope) for expression in extra]

    def rows(self):
        for row in self.inputs[0].rows():
            yield tuple(code(row) for code in self.code)

    def describe(self):
        return "Output " + ", ".join(item.title for item in self.items)


class Distinct(Plan):
    def __init__(self, source: Plan):
        super().__init__(source.scope, source)

    def rows(self):
        seen = set()
        for row in self.inputs[0].rows():
            if row not in seen:
                seen.add(row)
                yield row

    def describe(self):
        return "Distinct"


class Sort(Plan):
    def __init__(self, source: Plan, keys: list[tuple[int, bool]], width: int):
        super().__init__(source.scope, source)
        self.keys = keys
        self.width = width

    def rows(self):
        def order(a: Row, b: Row) -> int:
            for position, descending in self.keys:
                x, y = sort_key(a[position]), sort_key(b[position])
                if x != y:
                    return 1 if (x > y) != descending else -1
            return 0
        for row in sorted(self.inputs[0].rows(), key=cmp_to_key(order)):
            yield row[:self.width]

    def describe(self):
        return "Sort by " + ", ".join(f"#{i + 1}{' desc' * down}" for i, down in self.keys)


class Limit(Plan):
    def __init__(self, source: Plan, limit: Optional[int], offset: int):
        super().__init__(source.scope, source)
        self.limit = limit
        self.offset = offset

    def rows(self):
        stop = None if self.limit is None else self.offset + self.limit
        return islice(self.inputs[0].rows(), self.offset, stop)

    def describe(self):
        return f"Limit {'all' if self.limit is None else self.limit}" + f" from {self.offset}" * bool(self.offset)


# -- making a plan --------------------------------------------------------------
MIRRORED = {"=": "=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}


class Planner:
    def __init__(self, tables: dict[str, Table]):
        self.tables = tables

    def table(self, name: str) -> Table:
        try:
            return self.tables[name]
        except KeyError:
            raise SchemaError(f"no such table: {name}") from None

    def access(self, ref: n.TableRef, conditions: list[n.Expression]) -> Plan:
        """Read one table with an index if a condition allows it; used conditions are removed."""
        table = self.table(ref.name)
        plan: Plan = TableScan(table, ref.alias)
        mine = [c for c in conditions if plan.scope.can_resolve(c)]
        for condition in mine:
            conditions.remove(condition)
        for condition in mine:
            if (found := self._index_search(table, ref.alias, plan.scope, condition)) is not None:
                plan = found
                mine.remove(condition)
                break
        rest = join_and(mine)
        return plan if rest is None else Filter(plan, rest)

    def _index_search(self, table: Table, alias: str, scope: Scope,
                      condition: n.Expression) -> Optional[IndexScan]:
        match condition:
            case n.Binary(symbol, n.ColumnRef() as ref, n.Literal(value)) if symbol in MIRRORED:
                pass
            case n.Binary(symbol, n.Literal(value), n.ColumnRef() as ref) if symbol in MIRRORED:
                symbol = MIRRORED[symbol]
            case _:
                return None
        position = scope.find(ref)
        index = table.index_on(position)
        if index is None or value is None:
            return None
        value = table.columns[position].type.coerce(value)
        return IndexScan(table, alias, index, symbol, value)

    def join(self, left: Plan, join: n.Join, conditions: list[n.Expression]) -> Plan:
        keep_left = join.kind == "LEFT"
        right = self.access(join.table, [] if keep_left else conditions)
        parts = split_and(join.condition)
        for part in parts:
            match part:
                case n.Binary("=", a, b):
                    for x, y in ((a, b), (b, a)):
                        if left.scope.can_resolve(x) and right.scope.can_resolve(y):
                            rest = join_and([p for p in parts if p is not part])
                            return HashJoin(left, right, x, y, rest, keep_left)
        return NestedLoop(left, right, join.condition, keep_left)

    def plan(self, query: n.Select) -> Plan:
        conditions = split_and(query.where)
        if query.source is None:
            plan: Plan = OneRow()
        else:
            plan = self.access(query.source, conditions if not query.joins else [])
            for join in query.joins:
                plan = self.join(plan, join, conditions if len(query.joins) == 1 else [])
        rest = join_and(conditions)
        if rest is not None:
            plan = Filter(plan, rest)

        items = self._expand_stars(query.items, plan.scope)
        aliases = {item.alias: item.expression for item in items if item.alias}
        order = []
        for item in query.order_by:
            expression = item.expression
            if isinstance(expression, n.ColumnRef) and expression.table is None:
                expression = aliases.get(expression.name, expression)
            order.append((expression, item.descending))

        expressions = [item.expression for item in items] + [expression for expression, _ in order]
        if query.having is not None:
            expressions.append(query.having)
        calls = find_aggregates(expressions)
        if calls or query.group_by:
            keys = [aliases.get(k.name, k) if isinstance(k, n.ColumnRef) and not k.table else k
                    for k in query.group_by]
            plan = GroupBy(plan, keys, calls)
        if query.having is not None:
            plan = Filter(plan, query.having)

        sort_keys: list[tuple[int, bool]] = []
        extra: list[n.Expression] = []
        for expression, descending in order:
            match expression:
                case n.Literal(value=int(place)) if 1 <= place <= len(items):
                    sort_keys.append((place - 1, descending))
                case _:
                    outputs = [item.expression for item in items]
                    if expression in outputs:
                        sort_keys.append((outputs.index(expression), descending))
                    else:
                        sort_keys.append((len(items) + len(extra), descending))
                        extra.append(expression)
        if extra and query.distinct:
            raise SchemaError("with DISTINCT, ORDER BY can only use output columns")
        plan = Project(plan, items, extra)
        if query.distinct:
            plan = Distinct(plan)
        if sort_keys:
            plan = Sort(plan, sort_keys, len(items))
        if query.limit is not None or query.offset:
            plan = Limit(plan, query.limit, query.offset)
        return plan

    @staticmethod
    def _expand_stars(items: list[n.SelectItem], scope: Scope) -> list[n.SelectItem]:
        result = []
        for item in items:
            if not isinstance(item.expression, n.Star):
                result.append(item)
                continue
            wanted = item.expression.table
            columns = [(t, name) for t, name in scope.columns if wanted is None or t == wanted]
            if not columns:
                raise SchemaError(f"no such table: {wanted}" if wanted else "SELECT * needs a table")
            result.extend(n.SelectItem(n.ColumnRef(name, t)) for t, name in columns)
        return result
