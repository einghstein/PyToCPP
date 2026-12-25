"""The values a column can hold and how they compare."""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, Optional, Union

from .errors import SchemaError, TypeMismatchError

Value = Union[None, bool, int, float, str, date]
Row = tuple[Value, ...]

_ALIASES = {
    "INT": "INTEGER", "BIGINT": "INTEGER",
    "FLOAT": "REAL", "DOUBLE": "REAL",
    "VARCHAR": "TEXT", "STRING": "TEXT",
    "BOOL": "BOOLEAN",
}


class ColumnType(Enum):
    INTEGER = 1
    REAL = 2
    TEXT = 3
    BOOLEAN = 4
    DATE = 5

    @classmethod
    def parse(cls, name: str) -> ColumnType:
        name = name.upper()
        try:
            return cls[_ALIASES.get(name, name)]
        except KeyError:
            raise SchemaError(f"unknown type {name}") from None

    def coerce(self, value: Value) -> Value:
        """``value`` as this type; raises TypeMismatchError when it does not fit."""
        if value is None:
            return None
        match self:
            case ColumnType.INTEGER if isinstance(value, int) and not isinstance(value, bool):
                return value
            case ColumnType.INTEGER if isinstance(value, float) and value.is_integer():
                return int(value)
            case ColumnType.REAL if isinstance(value, (int, float)) and not isinstance(value, bool):
                return float(value)
            case ColumnType.TEXT if isinstance(value, str):
                return value
            case ColumnType.BOOLEAN if isinstance(value, bool):
                return value
            case ColumnType.DATE if isinstance(value, date):
                return value
            case ColumnType.DATE if isinstance(value, str):
                try:
                    return date.fromisoformat(value)
                except ValueError:
                    raise TypeMismatchError(f"{value!r} is not a date") from None
        raise TypeMismatchError(f"{show(value)} does not fit into {self.name}")


def type_name(value: Value) -> str:
    return "NULL" if value is None else type(value).__name__


def show(value: Value) -> str:
    """The value the way it is written in SQL."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, (str, date)):
        return "'" + str(value).replace("'", "''") + "'"
    return repr(value)


def sort_key(value: Value) -> tuple[int, Any]:
    """Orders every kind of value: NULL first, then numbers, texts and dates."""
    if value is None:
        return (0, 0)
    if isinstance(value, (bool, int, float)):
        return (1, value)
    if isinstance(value, str):
        return (2, value)
    return (3, value.toordinal())


def compare(left: Value, right: Value) -> Optional[int]:
    """-1, 0 or 1; None when one side is NULL."""
    if left is None or right is None:
        return None
    if isinstance(left, date) and isinstance(right, str):
        right = ColumnType.DATE.coerce(right)
    elif isinstance(right, date) and isinstance(left, str):
        left = ColumnType.DATE.coerce(left)
    a, b = sort_key(left), sort_key(right)
    if a[0] != b[0]:
        raise TypeMismatchError(f"cannot compare {type_name(left)} with {type_name(right)}")
    return (a > b) - (a < b)
