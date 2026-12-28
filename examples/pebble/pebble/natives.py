"""The functions and methods that every program has."""
from __future__ import annotations

import functools
import math
import random
from typing import TYPE_CHECKING, Any, Callable, TypeVar

from .source import RuntimeProblem
from .values import ErrorValue, Native, Range, check_key, equal, show, truthy, type_name
from .vm import compare, fits, is_int, is_number, iterate, place
from .code import Op

if TYPE_CHECKING:
    from .vm import Machine

Function = Callable[["Machine", list[Any]], Any]

NATIVES: dict[str, Native] = {}
METHODS: dict[str, dict[str, Native]] = {}


def native(least: int, most: int | None = None, *, name: str = "") -> Callable[[Function], Function]:
    """Makes a function that programs can call."""
    def register(function: Function) -> Function:
        shown = name or function.__name__.strip("_")
        NATIVES[shown] = Native(shown, function, least, least if most is None else most)
        return function
    return register


def method(types: str, least: int = 0, most: int | None = None, *, name: str = "") -> Callable[[Function], Function]:
    """The same for methods; the value itself is the first argument."""
    def register(function: Function) -> Function:
        shown = name or function.__name__.split("_", 1)[1]
        top = least if most is None else most
        for kind in types.split():
            METHODS.setdefault(kind, {})[shown] = Native(shown, function, least + 1, top + 1 if top >= 0 else -1)
        return function
    return register


def want(value: Any, kind: str, who: str) -> Any:
    if type_name(value) != kind and not (kind == "float" and is_number(value)):
        raise RuntimeProblem("type", f"{who} needs a {kind}, not a {type_name(value)}")
    return value


# -- functions ----------------------------------------------------------------
@native(0, -1, name="print")
def print_(machine: Machine, args: list[Any]) -> Any:
    machine.write(" ".join(show(a) for a in args) + "\n")


@native(1)
def type_(machine: Machine, args: list[Any]) -> Any:
    return type_name(args[0])


@native(1)
def text(machine: Machine, args: list[Any]) -> Any:
    return show(args[0])


@native(1)
def repr_(machine: Machine, args: list[Any]) -> Any:
    return show(args[0], True)


@native(1, 2)
def int_(machine: Machine, args: list[Any]) -> Any:
    value = args[0]
    try:
        if isinstance(value, str):
            return fits(int(value, want(args[1], "int", "int()") if len(args) > 1 else 10))
        if isinstance(value, bool):
            return int(value)
        if is_number(value):
            return fits(math.trunc(value))
    except ValueError:
        raise RuntimeProblem("value", f"{show(value, True)} is not an int") from None
    raise RuntimeProblem("type", f"a {type_name(value)} cannot become an int")


@native(1)
def float_(machine: Machine, args: list[Any]) -> Any:
    try:
        if isinstance(args[0], str) or is_number(args[0]):
            return float(args[0])
    except ValueError:
        raise RuntimeProblem("value", f"{show(args[0], True)} is not a number") from None
    raise RuntimeProblem("type", f"a {type_name(args[0])} cannot become a float")


@native(1)
def len_(machine: Machine, args: list[Any]) -> Any:
    if isinstance(args[0], (str, list, dict, Range)):
        return len(args[0])
    raise RuntimeProblem("type", f"a {type_name(args[0])} has no length")


@native(1)
def list_(machine: Machine, args: list[Any]) -> Any:
    return list(iterate(args[0]))


@native(1, 2)
def assert_(machine: Machine, args: list[Any]) -> Any:
    if not truthy(args[0]):
        raise RuntimeProblem("assert", show(args[1]) if len(args) > 1 else "this is not true")


@native(1, 2)
def error(machine: Machine, args: list[Any]) -> Any:
    """error("message") or error("kind", "message"): something to throw"""
    kind, message = args if len(args) == 2 else ("error", args[0])
    return ErrorValue(show(kind), show(message))


@native(1)
def chr_(machine: Machine, args: list[Any]) -> Any:
    try:
        return chr(want(args[0], "int", "chr()"))
    except (ValueError, OverflowError):
        raise RuntimeProblem("value", f"{args[0]} is not a character") from None


@native(1)
def ord_(machine: Machine, args: list[Any]) -> Any:
    if len(want(args[0], "text", "ord()")) != 1:
        raise RuntimeProblem("value", "ord() needs one character")
    return ord(args[0])


def _extreme_of(op: Op, name: str) -> Function:
    def best(machine: Machine, args: list[Any]) -> Any:
        values = list(iterate(args[0])) if len(args) == 1 else args
        if not values:
            raise RuntimeProblem("value", f"{name}() of nothing")
        return functools.reduce(lambda a, b: b if compare(op, b, a) else a, values)
    return best


for _name, _op in (("min", Op.LT), ("max", Op.GT)):
    NATIVES[_name] = Native(_name, _extreme_of(_op, _name), 1, -1)


@native(1)
def abs_(machine: Machine, args: list[Any]) -> Any:
    if not is_number(args[0]):
        raise RuntimeProblem("type", f"abs() needs a number, not a {type_name(args[0])}")
    return abs(args[0]) if isinstance(args[0], float) else fits(abs(args[0]))


@native(1, 2)
def round_(machine: Machine, args: list[Any]) -> Any:
    value = want(args[0], "float", "round()")
    if len(args) > 1 and isinstance(value, float):
        return round(value, want(args[1], "int", "round()"))
    return fits(round(value))


@native(1)
def sum_(machine: Machine, args: list[Any]) -> Any:
    whole, rest, floating = 0, 0.0, False
    for value in iterate(args[0]):
        if is_int(value):
            whole = fits(whole + value)
        else:
            rest += want(value, "float", "sum()")
            floating = True
    return whole + rest if floating else whole


@native(1)
def seed(machine: Machine, args: list[Any]) -> Any:
    random.seed(want(args[0], "int", "seed()"))


@native(0, 2, name="random")
def random_(machine: Machine, args: list[Any]) -> Any:
    if not args:
        return random.random()
    low, high = (0, args[0]) if len(args) == 1 else args
    if want(high, "int", "random()") <= want(low, "int", "random()"):
        raise RuntimeProblem("value", f"nothing between {low} and {high}")
    return random.randrange(low, high)


def _math(name: str, function: Callable[[float], float]) -> None:
    def compute(machine: Machine, args: list[Any]) -> Any:
        try:
            return function(float(want(args[0], "float", f"{name}()")))
        except ValueError:
            raise RuntimeProblem("value", f"{name}() has no value for {show(args[0])}") from None
    NATIVES[name] = Native(name, compute, 1, 1)


for _name, _function in {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "exp": math.exp, "log": math.log}.items():
    _math(_name, _function)


@native(1)
def floor(machine: Machine, args: list[Any]) -> Any:
    return fits(math.floor(want(args[0], "float", "floor()")))


@native(1)
def ceil(machine: Machine, args: list[Any]) -> Any:
    return fits(math.ceil(want(args[0], "float", "ceil()")))


# -- functions about functions ------------------------------------------------
@native(2)
@method("list range map text", 1, name="map")
def map_(machine: Machine, args: list[Any]) -> Any:
    return [machine.call(args[1], [x]) for x in iterate(args[0])]


@native(2)
@method("list range map text", 1, name="filter")
def filter_(machine: Machine, args: list[Any]) -> Any:
    return [x for x in iterate(args[0]) if truthy(machine.call(args[1], [x]))]


@native(3)
@method("list range map text", 2, name="reduce")
def reduce(machine: Machine, args: list[Any]) -> Any:
    items, start, function = args
    return functools.reduce(lambda a, b: machine.call(function, [a, b]), iterate(items), start)


@native(2)
@method("list range map text", 1, name="each")
def each(machine: Machine, args: list[Any]) -> Any:
    for item in iterate(args[0]):
        machine.call(args[1], [item])


@native(2)
@method("list range map text", 1, name="all")
def all_(machine: Machine, args: list[Any]) -> Any:
    return all(truthy(machine.call(args[1], [x])) for x in iterate(args[0]))


@native(2)
@method("list range map text", 1, name="any")
def any_(machine: Machine, args: list[Any]) -> Any:
    return any(truthy(machine.call(args[1], [x])) for x in iterate(args[0]))


@native(2, -1)
def zip_(machine: Machine, args: list[Any]) -> Any:
    return [list(group) for group in zip(*(list(iterate(a)) for a in args))]


@native(1, 2)
@method("list range map text", 0, 1, name="sorted")
def sorted_(machine: Machine, args: list[Any]) -> Any:
    items = list(iterate(args[0]))
    keys = [machine.call(args[1], [x]) for x in items] if len(args) > 1 else items

    def order(a: int, b: int) -> int:
        return -1 if compare(Op.LT, keys[a], keys[b]) else int(compare(Op.GT, keys[a], keys[b]))
    return [items[i] for i in sorted(range(len(items)), key=functools.cmp_to_key(order))]


# -- methods ------------------------------------------------------------------
@method("list", 1, -1)
def list_push(machine: Machine, args: list[Any]) -> Any:
    args[0].extend(args[1:])
    return args[0]


@method("list", 0, 1)
def list_pop(machine: Machine, args: list[Any]) -> Any:
    if not args[0]:
        raise RuntimeProblem("index", "pop() from an empty list")
    return args[0].pop(place(args[0], args[1], len(args[0])) if len(args) > 1 else -1)


@method("list", 2)
def list_insert(machine: Machine, args: list[Any]) -> Any:
    args[0].insert(want(args[1], "int", "insert()"), args[2])


@method("list text", 1)
def list_find(machine: Machine, args: list[Any]) -> Any:
    owner, wanted = args
    if isinstance(owner, str):
        return owner.find(want(wanted, "text", "find()"))
    return next((i for i, x in enumerate(owner) if equal(x, wanted)), -1)


@method("list text")
def list_reversed(machine: Machine, args: list[Any]) -> Any:
    return args[0][::-1]


@method("list range", 0, 1)
def list_join(machine: Machine, args: list[Any]) -> Any:
    between = want(args[1], "text", "join()") if len(args) > 1 else ""
    return between.join(map(show, iterate(args[0])))


@method("list text map", 1)
def list_count(machine: Machine, args: list[Any]) -> Any:
    owner, wanted = args
    if isinstance(owner, str) and isinstance(wanted, str):
        return owner.count(wanted)
    return sum(truthy(machine.call(wanted, [x])) for x in iterate(owner))


@method("map")
def map_keys(machine: Machine, args: list[Any]) -> Any:
    return list(args[0])


@method("map")
def map_values(machine: Machine, args: list[Any]) -> Any:
    return list(args[0].values())


@method("map", 1, 2)
def map_get(machine: Machine, args: list[Any]) -> Any:
    return args[0].get(check_key(args[1]), args[2] if len(args) > 2 else None)


@method("map", 1)
def map_remove(machine: Machine, args: list[Any]) -> Any:
    return args[0].pop(check_key(args[1]), None)


@method("text", 0, 1)
def text_split(machine: Machine, args: list[Any]) -> Any:
    if len(args) == 1:
        return args[0].split()
    if not want(args[1], "text", "split()"):
        raise RuntimeProblem("value", "split() needs something to split at")
    return args[0].split(args[1])


@method("text", 2)
def text_replace(machine: Machine, args: list[Any]) -> Any:
    return args[0].replace(want(args[1], "text", "replace()"), want(args[2], "text", "replace()"))


@method("text", 1, 2)
def text_pad(machine: Machine, args: list[Any]) -> Any:
    """At least so wide: a negative width puts the text to the right."""
    width, fill = want(args[1], "int", "pad()"), args[2] if len(args) > 2 else " "
    if len(want(fill, "text", "pad()")) != 1:
        raise RuntimeProblem("value", "pad() fills with one character")
    return args[0].ljust(width, fill) if width >= 0 else args[0].rjust(-width, fill)


def _simple(kind: str, **functions: Callable[[Any], Any]) -> None:
    for name, function in functions.items():
        METHODS.setdefault(kind, {})[name] = Native(name, lambda machine, args, f=function: f(args[0]), 1, 1)


_simple("text", upper=lambda t: t.upper(), lower=lambda t: t.lower(), trim=lambda t: t.strip(),
        lines=lambda t: t.splitlines(), is_digit=lambda t: t.isdigit(), is_letter=lambda t: t.isalpha())
_simple("float", is_whole=lambda f: f.is_integer())


@method("text", 1)
def text_starts_with(machine: Machine, args: list[Any]) -> Any:
    return args[0].startswith(want(args[1], "text", "starts_with()"))


@method("text", 1)
def text_ends_with(machine: Machine, args: list[Any]) -> Any:
    return args[0].endswith(want(args[1], "text", "ends_with()"))


@method("float int", 1)
def float_fixed(machine: Machine, args: list[Any]) -> Any:
    digits = want(args[1], "int", "fixed()")
    if not 0 <= digits <= 20:
        raise RuntimeProblem("value", "fixed() needs 0 to 20 digits")
    return f"{args[0]:.{digits}f}"
