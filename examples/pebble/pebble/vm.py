"""The machine that runs bytecode."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional

from .code import Code, Op
from .compiler import RecordPlan
from .lexer import MOST
from .source import RuntimeProblem, Span
from .values import (Bound, Cell, Closure, ErrorValue, Module, Native, Range, Record, Shape, check_key, equal, show,
                     truthy, type_name)

LEAST = -MOST - 1


class Thrown(RuntimeProblem):
    """A value thrown by the program itself."""

    def __init__(self, value: Any) -> None:
        super().__init__("thrown", show(value))
        self.value = value


@dataclass(slots=True)
class Frame:
    code: Code
    cells: list[Cell]
    module: Module
    slots: list[Any]
    given: int                          # how many arguments the call had
    base: int                           # height of the stack before the call
    at: int = 0
    tries: list[tuple[int, int]] = field(default_factory=list)      # (handler, height of the stack)

    @property
    def span(self) -> Span:
        return self.code.spans[max(0, self.at - 1)]


def fits(value: int) -> int:
    if LEAST <= value <= MOST:
        return value
    raise OverflowError


class Machine:
    def __init__(self, natives: dict[str, Any], methods: dict[str, dict[str, Native]], write: Callable[[str], Any],
                 load: Callable[[str, Module], Module], max_depth: int = 400, budget: int = 0) -> None:
        self.natives = natives
        self.methods = methods
        self.write = write
        self.load = load
        self.max_depth = max_depth
        self.budget = budget                                  # most instructions, 0: no limit
        self.stack: list[Any] = []
        self.frames: list[Frame] = []
        self.steps = 0
        self.profile: Optional[Counter[tuple[str, str]]] = None

    # -- entering and leaving -------------------------------------------------
    def execute(self, code: Code, module: Module) -> Any:
        """Runs the main code of a file."""
        self.enter(Closure(code, [], module), [])
        return self.run(len(self.frames) - 1)

    def call(self, function: Any, args: list[Any]) -> Any:
        """A call from a native function."""
        depth = len(self.frames)
        self.begin_call(function, args)
        return self.run(depth) if len(self.frames) > depth else self.stack.pop()

    def enter(self, closure: Closure, args: list[Any]) -> None:
        code = closure.code
        if not code.required <= len(args) <= len(code.params):
            raise RuntimeProblem("type", f"{code.name}() {self.wants(code.required, len(code.params))}, got {len(args)}")
        if len(self.frames) >= self.max_depth:
            raise RuntimeProblem("depth", f"more than {self.max_depth} calls inside each other")
        slots = args + [None] * (code.slots - len(args))
        self.frames.append(Frame(code, closure.cells, closure.module, slots, len(args), len(self.stack)))

    @staticmethod
    def wants(least: int, most: int) -> str:
        if least == most:
            return f"takes {least} argument" + "s" * (least != 1)
        return f"takes {least} to {most} arguments" if most >= 0 else f"takes at least {least} argument" + "s" * (least != 1)

    def begin_call(self, function: Any, args: list[Any]) -> None:
        """Either enters a function or leaves the result on the stack."""
        match function:
            case Closure():
                self.enter(function, args)
            case Native(name=name, least=least, most=most):
                if len(args) < least or 0 <= most < len(args):
                    raise RuntimeProblem("type", f"{name}() {self.wants(least, most)}, got {len(args)}")
                self.stack.append(function.function(self, args))
            case Bound(receiver=receiver, method=method):
                self.begin_call(method, [receiver, *args])
            case Shape(name=name, fields=fields, defaults=defaults):
                required = len(fields) - len(defaults)
                if not required <= len(args) <= len(fields):
                    raise RuntimeProblem("type", f"{name}() {self.wants(required, len(fields))}, got {len(args)}")
                self.stack.append(Record(function, args + defaults[len(args) - required:]))
            case _:
                raise RuntimeProblem("type", f"a {type_name(function)} cannot be called")

    def invoke(self, receiver: Any, name: str, args: list[Any]) -> None:
        match receiver:
            case Record(shape=shape, values=values):
                if (method := shape.methods.get(name)) is not None:
                    return self.enter(method, [receiver, *args])
                if name in values:
                    return self.begin_call(values[name], args)
            case Module():
                return self.begin_call(self.get_field(receiver, name), args)
            case dict() if name in receiver:
                return self.begin_call(receiver[name], args)
        native = self.methods.get(type_name(receiver), {}).get(name)
        if native is None:
            raise RuntimeProblem("name", f"a {type_name(receiver)} has no method '{name}'")
        self.begin_call(native, [receiver, *args])

    # -- running --------------------------------------------------------------
    def run(self, depth: int) -> Any:
        """Runs until only ``depth`` frames are left; the value the last one returned."""
        while True:
            try:
                return self.loop(depth)
            except RuntimeProblem as problem:
                self.unwind(problem, depth)
            except OverflowError:
                self.unwind(RuntimeProblem("overflow", "the number is too large"), depth)
            except ZeroDivisionError:
                self.unwind(RuntimeProblem("value", "division by zero"), depth)
            except ValueError as error:                       # floor() of an endless number and the like
                self.unwind(RuntimeProblem("value", str(error)), depth)

    def unwind(self, problem: RuntimeProblem, depth: int) -> None:
        """Goes to the nearest `catch`, or raises the problem again."""
        if problem.source is None:
            problem.source = self.frames[-1].code.source
            problem.span = self.frames[-1].span
        while len(self.frames) > depth:
            frame = self.frames[-1]
            if frame.tries and problem.kind != "budget":
                handler, height = frame.tries.pop()
                del self.stack[height:]
                self.stack.append(problem.value if isinstance(problem, Thrown) else ErrorValue(problem.kind, problem.message))
                frame.at = handler
                return
            problem.trace.append(f"{frame.code.name}, line {frame.code.source.position(frame.span.start)[0]}")
            del self.stack[frame.base:]
            self.frames.pop()
        raise problem

    def loop(self, depth: int) -> Any:
        stack = self.stack
        frame = self.frames[-1]
        code, slots = frame.code, frame.slots
        while True:
            op, arg = code.ops[frame.at], code.args[frame.at]
            frame.at += 1
            self.steps += 1
            if self.budget and self.steps > self.budget:
                raise RuntimeProblem("budget", f"stopped after {self.budget} instructions")
            if self.profile is not None:
                self.profile[code.name, op.name.lower()] += 1
            match op:
                case Op.LOAD:
                    stack.append(slots[arg])
                case Op.CONST:
                    stack.append(code.constants[arg])
                case Op.STORE:
                    slots[arg] = stack.pop()
                case Op.LOAD_GLOBAL:
                    name = code.names[arg]
                    if name not in frame.module.values:
                        raise RuntimeProblem("name", f"'{name}' has no value yet")
                    stack.append(frame.module.values[name])
                case Op.STORE_GLOBAL:
                    frame.module.values[code.names[arg]] = stack.pop()
                case Op.LOAD_NATIVE:
                    stack.append(self.natives[code.names[arg]])
                case Op.LOAD_CELL:
                    stack.append(slots[arg].value)
                case Op.STORE_CELL:
                    slots[arg].value = stack.pop()
                case Op.LOAD_CAPTURE:
                    stack.append(frame.cells[arg].value)
                case Op.STORE_CAPTURE:
                    frame.cells[arg].value = stack.pop()
                case Op.CELL:
                    slots[arg] = Cell()
                case Op.BOX:
                    slots[arg] = Cell(slots[arg])
                case Op.ADD | Op.SUB | Op.MUL | Op.DIV | Op.IDIV | Op.MOD | Op.POW:
                    right = stack.pop()
                    stack.append(arithmetic(op, stack.pop(), right))
                case Op.LT | Op.LE | Op.GT | Op.GE:
                    right = stack.pop()
                    stack.append(compare(op, stack.pop(), right))
                case Op.EQ:
                    right = stack.pop()
                    stack.append(equal(stack.pop(), right))
                case Op.NE:
                    right = stack.pop()
                    stack.append(not equal(stack.pop(), right))
                case Op.JUMP:
                    frame.at = arg
                case Op.JUMP_IF_FALSE:
                    if not truthy(stack.pop()):
                        frame.at = arg
                case Op.AND | Op.OR:
                    if truthy(stack[-1]) == (op is Op.OR):
                        frame.at = arg
                    else:
                        stack.pop()
                case Op.NIL:
                    stack.append(None)
                case Op.TRUE:
                    stack.append(True)
                case Op.FALSE:
                    stack.append(False)
                case Op.POP:
                    stack.pop()
                case Op.DUP:
                    stack.append(stack[-1])
                case Op.DUP_TWO:
                    stack.extend(stack[-2:])
                case Op.CALL:
                    args = self.take(arg)
                    self.begin_call(stack.pop(), args)
                    frame = self.frames[-1]
                    code, slots = frame.code, frame.slots
                case Op.INVOKE:
                    args = self.take(arg & 0xFF)
                    self.invoke(stack.pop(), code.names[arg >> 8], args)
                    frame = self.frames[-1]
                    code, slots = frame.code, frame.slots
                case Op.RETURN:
                    result = stack.pop()
                    del stack[frame.base:]
                    self.frames.pop()
                    if len(self.frames) == depth:
                        return result
                    stack.append(result)
                    frame = self.frames[-1]
                    code, slots = frame.code, frame.slots
                case Op.NEXT:
                    item = next(stack[-1], _DONE)
                    if item is _DONE:
                        stack.pop()
                        frame.at = arg
                    else:
                        stack.append(item)
                case Op.ITER:
                    stack.append(iterate(stack.pop()))
                case Op.INDEX:
                    index = stack.pop()
                    stack.append(get_item(stack.pop(), index))
                case Op.SET_INDEX:
                    value, index, owner = stack.pop(), stack.pop(), stack.pop()
                    set_item(owner, index, value)
                case Op.FIELD:
                    stack.append(self.get_field(stack.pop(), code.names[arg]))
                case Op.SET_FIELD:
                    value, owner = stack.pop(), stack.pop()
                    self.set_field(owner, code.names[arg], value)
                case Op.IN:
                    right = stack.pop()
                    stack.append(contains(right, stack.pop()))
                case Op.NEG:
                    value = stack.pop()
                    if not is_number(value):
                        raise RuntimeProblem("type", f"a {type_name(value)} has no negative")
                    stack.append(-value if isinstance(value, float) else fits(-value))
                case Op.NOT:
                    stack.append(not truthy(stack.pop()))
                case Op.LIST:
                    stack.append(self.take(arg))
                case Op.MAP:
                    parts = self.take(2 * arg)
                    stack.append({check_key(k): v for k, v in zip(parts[::2], parts[1::2])})
                case Op.RANGE:
                    high, low = stack.pop(), stack.pop()
                    if not is_int(low) or not is_int(high):
                        raise RuntimeProblem("type", f"a range goes from int to int, not {type_name(low)} to {type_name(high)}")
                    stack.append(Range(low, fits(high + arg)))
                case Op.TEXT:
                    stack.append("".join(map(show, self.take(arg))))
                case Op.CLOSURE:
                    inner: Code = code.constants[arg]
                    cells = [slots[at] if own else frame.cells[at] for own, at in inner.captures]
                    stack.append(Closure(inner, cells, frame.module))
                case Op.RECORD:
                    plan: RecordPlan = code.constants[arg]
                    methods = dict(zip(plan.methods, self.take(len(plan.methods))))
                    defaults = self.take(len(plan.fields) - plan.required)
                    stack.append(Shape(plan.name, plan.fields, defaults, methods))
                case Op.UNPACK:
                    items = list(iterate(stack.pop()))
                    if len(items) != arg:
                        raise RuntimeProblem("value", f"{arg} names for {len(items)} value" + "s" * (len(items) != 1))
                    stack.extend(reversed(items))
                case Op.DEFAULT:
                    if arg & 0xFF < frame.given:
                        frame.at = arg >> 8
                case Op.TRY:
                    frame.tries.append((arg, len(stack)))
                case Op.END_TRY:
                    frame.tries.pop()
                case Op.THROW:
                    value = stack.pop()
                    raise RuntimeProblem(value.kind, value.message) if isinstance(value, ErrorValue) else Thrown(value)
                case Op.IMPORT:
                    stack.append(self.load(code.constants[arg], frame.module))
                case _:
                    raise NotImplementedError(op)

    def take(self, count: int) -> list[Any]:
        """The top ``count`` values, the oldest first."""
        if not count:
            return []
        values = self.stack[-count:]
        del self.stack[-count:]
        return values

    # -- fields ---------------------------------------------------------------
    def get_field(self, owner: Any, name: str) -> Any:
        match owner:
            case Record(shape=shape, values=values):
                if name in values:
                    return values[name]
                if name in shape.methods:
                    return Bound(owner, shape.methods[name])
                raise RuntimeProblem("name", f"{shape.name} has no field '{name}'")
            case Module(values=values, name=module):
                if name in values and not name.startswith("_"):
                    return values[name]
                raise RuntimeProblem("name", f"module {module} has no '{name}'")
            case dict() if name in owner:
                return owner[name]
            case ErrorValue(kind=kind, message=message) if name in ("kind", "message"):
                return kind if name == "kind" else message
        native = self.methods.get(type_name(owner), {}).get(name)
        if native is not None:
            return Bound(owner, native)
        raise RuntimeProblem("name", f"a {type_name(owner)} has no field '{name}'")

    def set_field(self, owner: Any, name: str, value: Any) -> None:
        match owner:
            case Record(shape=shape, values=values):
                if name not in values:
                    raise RuntimeProblem("name", f"{shape.name} has no field '{name}'")
                values[name] = value
            case dict():
                owner[name] = value
            case _:
                raise RuntimeProblem("type", f"a {type_name(owner)} has no fields to change")


_DONE = object()


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


_SIGNS = {Op.ADD: "+", Op.SUB: "-", Op.MUL: "*", Op.DIV: "/", Op.IDIV: "//", Op.MOD: "%", Op.POW: "**",
          Op.LT: "<", Op.LE: "<=", Op.GT: ">", Op.GE: ">="}


def arithmetic(op: Op, a: Any, b: Any) -> Any:
    if is_int(a) and is_int(b):
        return integers(op, a, b)
    if is_number(a) and is_number(b):
        return floats(op, float(a), float(b))
    match op, a, b:
        case Op.ADD, str(), str():
            return a + b
        case Op.ADD, list(), list():
            return a + b
        case Op.MUL, str() | list(), int() if not isinstance(b, bool):
            if b > 10_000_000 // max(1, len(a)):
                raise RuntimeProblem("value", "the result is too long")
            return a * b
        case Op.ADD, dict(), dict():
            return a | b
    hint = "; write \"{x}\" to put a value into a text" if op == Op.ADD and isinstance(a, str) != isinstance(b, str) else ""
    raise RuntimeProblem("type", f"cannot compute {type_name(a)} {_SIGNS[op]} {type_name(b)}{hint}")


def integers(op: Op, a: int, b: int) -> Any:
    match op:
        case Op.ADD:
            return fits(a + b)
        case Op.SUB:
            return fits(a - b)
        case Op.MUL:
            return fits(a * b)
        case Op.DIV:
            return a / b
        case Op.IDIV:
            return fits(a // b)
        case Op.MOD:
            return a % b
    if b < 0:
        return float(a) ** b
    if b > 63 and abs(a) > 1:
        raise OverflowError
    return fits(a ** b)


def floats(op: Op, a: float, b: float) -> float:
    match op:
        case Op.ADD:
            return a + b
        case Op.SUB:
            return a - b
        case Op.MUL:
            return a * b
        case Op.DIV:
            return a / b
        case Op.IDIV:
            return a // b
        case Op.MOD:
            return a % b
    if a < 0 and not b.is_integer():
        raise RuntimeProblem("value", "a negative number has no such power")
    return a ** b


def compare(op: Op, a: Any, b: Any) -> bool:
    if is_number(a) and is_number(b) or isinstance(a, str) and isinstance(b, str):
        match op:
            case Op.LT:
                return a < b
            case Op.LE:
                return a <= b
            case Op.GT:
                return a > b
        return a >= b
    if isinstance(a, list) and isinstance(b, list):
        for x, y in zip(a, b):
            if not equal(x, y):
                return compare(op, x, y)
        return compare(op, len(a), len(b))
    raise RuntimeProblem("type", f"cannot compare {type_name(a)} {_SIGNS[op]} {type_name(b)}")


def contains(owner: Any, item: Any) -> bool:
    match owner:
        case str() if isinstance(item, str):
            return item in owner
        case list():
            return any(equal(item, x) for x in owner)
        case dict():
            return check_key(item) in owner
        case Range():
            return is_int(item) and item in owner
    raise RuntimeProblem("type", f"cannot look for a {type_name(item)} in a {type_name(owner)}")


def iterate(value: Any) -> Iterator[Any]:
    match value:
        case Range() | str():
            return iter(value)
        case list():
            return iter(value)
        case dict():
            return iter([[k, v] for k, v in value.items()])
    raise RuntimeProblem("type", f"a {type_name(value)} has no items")


def place(owner: Any, index: Any, size: int) -> int:
    if not is_int(index):
        raise RuntimeProblem("type", f"the index of a {type_name(owner)} is an int, not a {type_name(index)}")
    if not -size <= index < size:
        raise RuntimeProblem("index", f"index {index} is outside a {type_name(owner)} of length {size}")
    return index


def get_item(owner: Any, index: Any) -> Any:
    match owner:
        case list() | str():
            if isinstance(index, Range):
                return owner[index.low:index.high]
            return owner[place(owner, index, len(owner))]
        case dict():
            if check_key(index) not in owner:
                raise RuntimeProblem("key", f"the map has no key {show(index, True)}")
            return owner[index]
        case Range(low=low, high=high):
            at = place(owner, index, len(owner))
            return (low if at >= 0 else high) + at
    raise RuntimeProblem("type", f"a {type_name(owner)} has no items")


def set_item(owner: Any, index: Any, value: Any) -> None:
    match owner:
        case list():
            owner[place(owner, index, len(owner))] = value
        case dict():
            owner[check_key(index)] = value
        case _:
            raise RuntimeProblem("type", f"the items of a {type_name(owner)} cannot be changed")
