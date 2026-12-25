"""The public face: runs SQL, keeps an undo log for transactions."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Optional

from . import nodes as n
from . import storage
from .errors import DatabaseError, SchemaError, TransactionError
from .expressions import Scope, compile_expression, truth
from .parser import parse
from .planner import Planner
from .table import Table
from .values import Row, Value

log = logging.getLogger("minidb")


@dataclass
class Result:
    """What a statement gave back."""
    columns: list[str] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)
    changed: int = 0
    message: str = ""

    def __iter__(self) -> Iterator[Row]:
        return iter(self.rows)

    def __len__(self) -> int:
        return len(self.rows)

    def scalar(self) -> Value:
        if not self.rows:
            return None
        return self.rows[0][0]

    def dicts(self) -> list[dict[str, Value]]:
        return [dict(zip(self.columns, row)) for row in self.rows]


class Database:
    def __init__(self, path: Optional[str | Path] = None):
        self.path = Path(path) if path is not None else None
        self.tables: dict[str, Table] = {}
        self._undo: Optional[list[Callable[[], object]]] = None
        self.statements = 0
        if self.path is not None and self.path.exists():
            self.tables = storage.load(self.path)
            log.info("loaded %d tables from %s", len(self.tables), self.path.name)

    # -- running SQL --------------------------------------------------------
    def execute(self, sql: str) -> Result:
        """Run one or more statements and return the last result."""
        result = Result()
        for statement in parse(sql):
            result = self.run(statement)
        return result

    def run(self, statement: n.Statement) -> Result:
        self.statements += 1
        handler = getattr(self, f"_run_{type(statement).__name__.lower()}", None)
        if handler is None:
            raise DatabaseError(f"cannot run {type(statement).__name__}")
        log.debug("running %s", type(statement).__name__)
        if self._undo is not None or isinstance(statement, n.Transaction):
            return handler(statement)
        with self.transaction():                 # a failed statement leaves nothing behind
            return handler(statement)

    def query(self, sql: str) -> list[dict[str, Value]]:
        return self.execute(sql).dicts()

    @contextmanager
    def transaction(self) -> Iterator[Database]:
        self.begin()
        try:
            yield self
        except BaseException:
            self.rollback()
            raise
        else:
            self.commit()

    def begin(self) -> None:
        if self._undo is not None:
            raise TransactionError("a transaction is running already")
        self._undo = []

    def commit(self) -> None:
        if self._undo is None:
            raise TransactionError("no transaction is running")
        self._undo = None

    def rollback(self) -> int:
        if self._undo is None:
            raise TransactionError("no transaction is running")
        steps, self._undo = self._undo, None
        for step in reversed(steps):
            step()
        if steps:
            log.warning("rolled back %d changes", len(steps))
        return len(steps)

    def _remember(self, step: Callable[[], object]) -> None:
        if self._undo is not None:
            self._undo.append(step)

    def _table(self, name: str) -> Table:
        return Planner(self.tables).table(name)

    # -- one method per statement -------------------------------------------
    def _run_createtable(self, statement: n.CreateTable) -> Result:
        if statement.name in self.tables:
            if statement.if_not_exists:
                return Result(message=f"table {statement.name} exists already")
            raise SchemaError(f"table {statement.name} exists already")
        self.tables[statement.name] = Table(statement.name, statement.columns)
        self._remember(lambda: self.tables.pop(statement.name))
        return Result(message=f"table {statement.name} created")

    def _run_droptable(self, statement: n.DropTable) -> Result:
        if statement.if_exists and statement.name not in self.tables:
            return Result(message=f"no table {statement.name}")
        table = self._table(statement.name)
        del self.tables[statement.name]
        self._remember(lambda: self.tables.setdefault(table.name, table))
        return Result(message=f"table {statement.name} dropped")

    def _run_createindex(self, statement: n.CreateIndex) -> Result:
        table = self._table(statement.table)
        if any(statement.name in other.indexes for other in self.tables.values()):
            raise SchemaError(f"index {statement.name} exists already")
        index = table.create_index(statement.name, statement.column, statement.unique)
        self._remember(lambda: table.indexes.pop(statement.name))
        return Result(message=f"index {statement.name} created with {len(index.tree)} keys")

    def _run_insert(self, statement: n.Insert) -> Result:
        table = self._table(statement.table)
        names = statement.columns or [column.name for column in table.columns]
        places = [table.position(name) for name in names]
        nothing = Scope([])
        for expressions in statement.rows:
            if len(expressions) != len(places):
                raise SchemaError(f"{len(places)} columns but {len(expressions)} values")
            values = [column.default for column in table.columns]
            for place, expression in zip(places, expressions):
                values[place] = compile_expression(expression, nothing)(())
            for place, column in enumerate(table.columns):
                if column.primary_key and values[place] is None:
                    values[place] = table.next_number        # numbers itself
            number = table.insert(values)
            self._remember(lambda number=number: table.take(number))
        return Result(changed=len(statement.rows), message=f"{len(statement.rows)} rows added")

    def _matching(self, table: Table, where: Optional[n.Expression]) -> Iterator[tuple[int, Row]]:
        scope = Scope((table.name, column.name) for column in table.columns)
        test = compile_expression(where, scope) if where is not None else None
        for number, row in list(table.scan()):
            if test is None or truth(test(row)):
                yield number, row

    def _run_update(self, statement: n.Update) -> Result:
        table = self._table(statement.table)
        scope = Scope((table.name, column.name) for column in table.columns)
        changes = {table.position(name): compile_expression(expression, scope)
                   for name, expression in statement.changes.items()}
        count = 0
        for number, row in self._matching(table, statement.where):
            values = list(row)
            for place, code in changes.items():
                values[place] = code(row)
            old = table.update(number, values)

            def restore(number=number, old=old):
                table.take(number)
                table.put(number, old)
            self._remember(restore)
            count += 1
        return Result(changed=count, message=f"{count} rows changed")

    def _run_delete(self, statement: n.Delete) -> Result:
        table = self._table(statement.table)
        count = 0
        for count, (number, _) in enumerate(self._matching(table, statement.where), start=1):
            row = table.take(number)
            self._remember(lambda number=number, row=row: table.put(number, row))
        return Result(changed=count, message=f"{count} rows deleted")

    def _run_select(self, statement: n.Select) -> Result:
        plan = Planner(self.tables).plan(statement)
        titles = [name for _, name in plan.scope.columns]
        return Result(titles, list(plan.rows()))

    def _run_explain(self, statement: n.Explain) -> Result:
        plan = Planner(self.tables).plan(statement.query)
        return Result(["plan"], [(line,) for line in plan.explain()])

    def _run_transaction(self, statement: n.Transaction) -> Result:
        match statement.action:
            case "BEGIN":
                self.begin()
                return Result(message="transaction started")
            case "COMMIT":
                self.commit()
                return Result(message="transaction finished")
            case _:
                count = self.rollback()
                return Result(changed=count, message=f"{count} changes undone")

    def save(self, path: Optional[str | Path] = None) -> int:
        target = path or self.path
        if target is None:
            raise DatabaseError("no file name")
        size = storage.save(self.tables, target)
        log.info("saved %d tables, %d bytes", len(self.tables), size)
        return size
