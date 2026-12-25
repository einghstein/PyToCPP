"""The functions of the SQL dialect: plain ones by decorator, aggregates as classes."""
from __future__ import annotations

import math
from abc import ABC, abstractmethod
from datetime import date
from typing import Callable, NamedTuple, Optional

from .errors import SchemaError, TypeMismatchError
from .values import Value, compare, show, type_name


class Function(NamedTuple):
    name: str
    code: Callable[..., Value]
    least: int
    most: Optional[int]
    takes_null: bool

    def check_count(self, count: int) -> None:
        if count < self.least or (self.most is not None and count > self.most):
            wanted = str(self.least) if self.least == self.most else f"{self.least} to {self.most or 'any'}"
            raise SchemaError(f"{self.name}() takes {wanted} arguments, got {count}")


FUNCTIONS: dict[str, Function] = {}


def sql_function(name: str, least: int, most: Optional[int] = -1, takes_null: bool = False):
    def register(code: Callable[..., Value]) -> Callable[..., Value]:
        FUNCTIONS[name] = Function(name, code, least, least if most == -1 else most, takes_null)
        return code
    return register


@sql_function("upper", 1)
def _upper(text):
    return str(text).upper()


@sql_function("lower", 1)
def _lower(text):
    return str(text).lower()


@sql_function("length", 1)
def _length(text):
    return len(str(text))


@sql_function("substr", 2, 3)
def _substr(text, start, length=None):
    begin = start - 1 if start > 0 else len(text) + start
    return text[begin:] if length is None else text[begin:begin + length]


@sql_function("replace", 3)
def _replace(text, old, new):
    return text.replace(old, new)


@sql_function("round", 1, 2)
def _round(number, digits=0):
    return round(float(number), digits)


@sql_function("abs", 1)
def _abs(number):
    if isinstance(number, (str, date)):
        raise TypeMismatchError(f"abs() needs a number, not {type_name(number)}")
    return abs(number)


@sql_function("sqrt", 1)
def _sqrt(number):
    return math.sqrt(number) if number >= 0 else None


@sql_function("coalesce", 1, None, takes_null=True)
def _coalesce(*values):
    return next((value for value in values if value is not None), None)


@sql_function("nullif", 2)
def _nullif(a, b):
    return None if a == b else a


@sql_function("year", 1)
def _year(day):
    return day.year


@sql_function("month", 1)
def _month(day):
    return day.month


# -- aggregates --------------------------------------------------------------
class Aggregate(ABC):
    """Collects the values of one group."""

    @abstractmethod
    def add(self, value: Value) -> None: ...

    @abstractmethod
    def result(self) -> Value: ...


class Count(Aggregate):
    def __init__(self):
        self.count = 0

    def add(self, value):
        self.count += 1

    def result(self):
        return self.count


class Sum(Aggregate):
    def __init__(self):
        self.total = None

    def add(self, value):
        if isinstance(value, (str, date)):
            raise TypeMismatchError(f"cannot add up {show(value)}")
        self.total = value if self.total is None else self.total + value

    def result(self):
        return self.total


class Average(Sum):
    def __init__(self):
        super().__init__()
        self.count = 0

    def add(self, value):
        super().add(value)
        self.count += 1

    def result(self):
        return self.total / self.count if self.count else None


class Extreme(Aggregate):
    """MIN and MAX: ``sign`` says which side wins."""
    sign = 0

    def __init__(self):
        self.best: Value = None

    def add(self, value):
        if self.best is None or compare(value, self.best) == self.sign:
            self.best = value

    def result(self):
        return self.best


class Minimum(Extreme):
    sign = -1


class Maximum(Extreme):
    sign = 1


class GroupConcat(Aggregate):
    def __init__(self):
        self.parts: list[str] = []

    def add(self, value):
        self.parts.append(str(value))

    def result(self):
        return ",".join(self.parts) or None


AGGREGATES: dict[str, type[Aggregate]] = {
    "count": Count,
    "sum": Sum,
    "avg": Average,
    "min": Minimum,
    "max": Maximum,
    "group_concat": GroupConcat,
}
