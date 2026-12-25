"""Tables: rows by number, constraints and indexes."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Optional

from .btree import BPlusTree
from .errors import ConstraintError, SchemaError
from .nodes import ColumnDef
from .values import Row, Value, show, sort_key

Key = tuple[int, Any]


class Index:
    """Finds the numbers of the rows that have a value. NULL is not in the index."""

    def __init__(self, name: str, column: int, unique: bool = False):
        self.name = name
        self.column = column
        self.unique = unique
        self.tree: BPlusTree[Key, set[int]] = BPlusTree()

    def add(self, number: int, row: Row) -> None:
        value = row[self.column]
        if value is None:
            return
        key = sort_key(value)
        numbers = self.tree.get(key)
        if numbers is None:
            self.tree[key] = {number}
        else:
            numbers.add(number)

    def remove(self, number: int, row: Row) -> None:
        value = row[self.column]
        if value is None:
            return
        key = sort_key(value)
        numbers = self.tree.get(key)
        assert numbers is not None
        numbers.discard(number)
        if not numbers:
            del self.tree[key]

    def holds(self, value: Value) -> bool:
        return value is not None and sort_key(value) in self.tree

    def search(self, low: Optional[Key], high: Optional[Key],
               include_low: bool = True, include_high: bool = True) -> Iterator[int]:
        for _, numbers in self.tree.items(low, high, include_low=include_low, include_high=include_high):
            yield from sorted(numbers)


class Table:
    def __init__(self, name: str, columns: list[ColumnDef]):
        self.name = name
        self.columns = columns
        self.rows: dict[int, Row] = {}
        self.next_number = 1
        self.indexes: dict[str, Index] = {}
        names = [column.name for column in columns]
        if len(set(names)) < len(names):
            twice = next(name for name in names if names.count(name) > 1)
            raise SchemaError(f"column {twice} appears twice in {name}")
        for i, column in enumerate(columns):
            if column.unique:
                index_name = f"{name}_{column.name}_key"
                self.indexes[index_name] = Index(index_name, i, unique=True)

    def __len__(self) -> int:
        return len(self.rows)

    def __repr__(self) -> str:
        return f"<Table {self.name}: {len(self.columns)} columns, {len(self)} rows>"

    def position(self, column: str) -> int:
        for i, definition in enumerate(self.columns):
            if definition.name == column:
                return i
        raise SchemaError(f"table {self.name} has no column {column}")

    def scan(self) -> Iterator[tuple[int, Row]]:
        yield from sorted(self.rows.items())

    def index_on(self, position: int) -> Optional[Index]:
        return next((index for index in self.indexes.values() if index.column == position), None)

    def _checked(self, values: list[Value], old: Optional[Row] = None) -> Row:
        row = []
        for column, value in zip(self.columns, values, strict=True):
            value = column.type.coerce(value)
            if value is None and column.not_null:
                raise ConstraintError(self.name, column.name, "must not be NULL")
            row.append(value)
        for index in self.indexes.values():
            value = row[index.column]
            changed = old is None or old[index.column] != value
            if index.unique and changed and index.holds(value):
                raise ConstraintError(self.name, self.columns[index.column].name,
                                      f"{show(value)} exists already")
        return tuple(row)

    def insert(self, values: list[Value]) -> int:
        row = self._checked(values)
        number = self.next_number
        self.next_number += 1
        self.put(number, row)
        return number

    def put(self, number: int, row: Row) -> None:
        self.rows[number] = row
        for index in self.indexes.values():
            index.add(number, row)

    def update(self, number: int, values: list[Value]) -> Row:
        """Store new values and return the old row."""
        old = self.rows[number]
        row = self._checked(values, old)
        self.take(number)
        self.put(number, row)
        return old

    def take(self, number: int) -> Row:
        row = self.rows.pop(number)
        for index in self.indexes.values():
            index.remove(number, row)
        return row

    def create_index(self, name: str, column: str, unique: bool) -> Index:
        index = Index(name, self.position(column), unique)
        for number, row in self.scan():
            if unique and index.holds(row[index.column]):
                raise ConstraintError(self.name, column, f"{show(row[index.column])} is there more than once")
            index.add(number, row)
        self.indexes[name] = index
        return index
