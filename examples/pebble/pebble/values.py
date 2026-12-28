"""What programs work with.  nil, booleans, numbers, texts, lists and maps are those of Python."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional

from .code import Code
from .source import RuntimeProblem

if TYPE_CHECKING:
    from .vm import Machine


class Cell:
    """A variable that outlives its function."""

    __slots__ = ("value",)

    def __init__(self, value: Any = None) -> None:
        self.value = value


@dataclass(eq=False, slots=True)
class Module:
    """The global variables of a file."""

    name: str
    folder: str = "."
    values: dict[str, Any] = field(default_factory=dict)


@dataclass(eq=False, slots=True)
class Closure:
    code: Code
    cells: list[Cell]
    module: Module


@dataclass(eq=False, slots=True)
class Native:
    name: str
    function: Callable[[Machine, list[Any]], Any]
    least: int
    most: int                           # -1: any number


@dataclass(eq=False)
class Shape:
    """A record type."""

    name: str
    fields: list[str]
    defaults: list[Any]
    methods: dict[str, Closure]


class Record:
    __slots__ = ("shape", "values")

    def __init__(self, shape: Shape, values: list[Any]) -> None:
        self.shape = shape
        self.values = dict(zip(shape.fields, values))


@dataclass(eq=False, slots=True)
class Bound:
    """object.method without the call"""

    receiver: Any
    method: Any


@dataclass(frozen=True)
class Range:
    low: int
    high: int                           # not in it

    def __len__(self) -> int:
        return max(0, self.high - self.low)

    def __contains__(self, item: object) -> bool:
        return isinstance(item, int) and self.low <= item < self.high

    def __iter__(self) -> Iterator[int]:
        return iter(range(self.low, self.high))


@dataclass(eq=False)
class ErrorValue:
    """What `catch` gives for an error of the machine."""

    kind: str
    message: str


def type_name(value: Any) -> str:
    match value:
        case None:
            return "nil"
        case bool():
            return "bool"
        case int():
            return "int"
        case float():
            return "float"
        case str():
            return "text"
        case list():
            return "list"
        case dict():
            return "map"
        case Record(shape=shape):
            return shape.name
        case Closure() | Native() | Bound():
            return "function"
        case Shape():
            return "record type"
        case Range():
            return "range"
        case ErrorValue():
            return "error"
        case Module():
            return "module"
    return "unknown"


def truthy(value: Any) -> bool:
    return value is not None and value is not False


def equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float, str)) and isinstance(b, (int, float, str)):
        return a == b
    match a, b:
        case list(), list():
            return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
        case dict(), dict():
            return a.keys() == b.keys() and all(equal(v, b[k]) for k, v in a.items())
        case Record(), Record():
            return a.shape is b.shape and all(equal(v, b.values[k]) for k, v in a.values.items())
        case Range(), Range():
            return a == b
    return a is b


_QUOTED = str.maketrans({'"': '\\"', "\\": "\\\\", "\n": "\\n", "\t": "\\t", "{": "\\{", "}": "\\}"})


def show(value: Any, quoted: bool = False, inside: Optional[list[Any]] = None) -> str:
    """The text print() writes; texts inside other values are quoted."""
    match value:
        case None:
            return "nil"
        case True:
            return "true"
        case False:
            return "false"
        case str():
            return f'"{value.translate(_QUOTED)}"' if quoted else value
        case float():
            return f"{value:.0f}.0" if value.is_integer() and abs(value) < 1e16 else repr(value)
        case int():
            return str(value)
    inside = inside or []
    if any(value is outer for outer in inside):
        return "..."
    inside = [*inside, value]
    match value:
        case list():
            return "[" + ", ".join(show(v, True, inside) for v in value) + "]"
        case dict():
            return "{" + ", ".join(f"{show(k, True)}: {show(v, True, inside)}" for k, v in value.items()) + "}"
        case Record():
            return f"{value.shape.name}({', '.join(f'{k}: {show(v, True, inside)}' for k, v in value.values.items())})"
        case Range(low=low, high=high):
            return f"{low}..{high}"
        case Closure():
            return f"<fn {value.code.name}>"
        case Native():
            return f"<native {value.name}>"
        case Bound():
            return f"<method of {type_name(value.receiver)}>"
        case Shape():
            return f"<record {value.name}>"
        case ErrorValue():
            return f"{value.kind} error: {value.message}"
        case Module():
            return f"<module {value.name}>"
    return repr(value)


def check_key(key: Any) -> Any:
    """Keys of maps are texts and numbers."""
    if isinstance(key, (str, int, float)) and not isinstance(key, bool):
        return key
    raise RuntimeProblem("type", f"a {type_name(key)} cannot be a key of a map")
