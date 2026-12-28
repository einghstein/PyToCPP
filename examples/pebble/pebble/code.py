"""Bytecode: what the compiler makes and the machine runs."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, auto, unique
from typing import Any, Iterator

from .source import Source, Span


@unique
class Op(IntEnum):
    CONST = 0
    NIL = auto()
    TRUE = auto()
    FALSE = auto()
    POP = auto()
    DUP = auto()
    DUP_TWO = auto()
    LOAD = auto()
    STORE = auto()
    LOAD_CELL = auto()
    STORE_CELL = auto()
    CELL = auto()               # an empty cell for a captured variable
    BOX = auto()                # a parameter moves into a cell
    LOAD_CAPTURE = auto()
    STORE_CAPTURE = auto()
    LOAD_GLOBAL = auto()
    STORE_GLOBAL = auto()
    LOAD_NATIVE = auto()
    ADD = auto()
    SUB = auto()
    MUL = auto()
    DIV = auto()
    IDIV = auto()
    MOD = auto()
    POW = auto()
    EQ = auto()
    NE = auto()
    LT = auto()
    LE = auto()
    GT = auto()
    GE = auto()
    IN = auto()
    NEG = auto()
    NOT = auto()
    JUMP = auto()
    JUMP_IF_FALSE = auto()      # takes the value away
    AND = auto()                # jumps and keeps a value that is false
    OR = auto()                 # jumps and keeps a value that is true
    LIST = auto()
    MAP = auto()
    RANGE = auto()
    TEXT = auto()
    INDEX = auto()
    SET_INDEX = auto()
    FIELD = auto()
    SET_FIELD = auto()
    CALL = auto()
    INVOKE = auto()             # name << 8 | number of arguments
    CLOSURE = auto()
    RECORD = auto()
    RETURN = auto()
    ITER = auto()
    NEXT = auto()               # pushes the next item, or jumps
    UNPACK = auto()
    TRY = auto()
    END_TRY = auto()
    THROW = auto()
    IMPORT = auto()
    DEFAULT = auto()            # jumps if the parameter got a value


JUMPS = frozenset({Op.JUMP, Op.JUMP_IF_FALSE, Op.AND, Op.OR, Op.NEXT, Op.TRY})

BINARY = {
    "+": Op.ADD, "-": Op.SUB, "*": Op.MUL, "/": Op.DIV, "//": Op.IDIV, "%": Op.MOD, "**": Op.POW,
    "==": Op.EQ, "!=": Op.NE, "<": Op.LT, "<=": Op.LE, ">": Op.GT, ">=": Op.GE, "in": Op.IN,
}


@dataclass
class Code:
    """One compiled function."""

    name: str
    source: Source
    params: list[str] = field(default_factory=list)
    required: int = 0
    slots: int = 0
    ops: list[Op] = field(default_factory=list)
    args: list[int] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)
    constants: list[Any] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    captures: list[tuple[bool, int]] = field(default_factory=list)      # (from the slots of the maker?, where)

    def __len__(self) -> int:
        return len(self.ops)

    def emit(self, op: Op, arg: int = 0, span: Span = Span(0, 0)) -> int:
        self.ops.append(op)
        self.args.append(arg)
        self.spans.append(span)
        return len(self.ops) - 1

    def patch(self, at: int) -> None:
        """The jump at ``at`` goes to the next instruction."""
        self.args[at] = len(self.ops)

    def constant(self, value: Any) -> int:
        for i, known in enumerate(self.constants):
            if type(known) is type(value) and known == value and not isinstance(value, Code):
                return i
        self.constants.append(value)
        return len(self.constants) - 1

    def name_index(self, name: str) -> int:
        if name not in self.names:
            self.names.append(name)
        return self.names.index(name)

    def inner(self) -> Iterator[Code]:
        """This code and that of all functions in it."""
        yield self
        for value in self.constants:
            if isinstance(value, Code):
                yield from value.inner()


def disassemble(code: Code) -> Iterator[str]:
    yield f"== {code.name}({', '.join(code.params)}) slots={code.slots} captures={len(code.captures)}"
    targets = {arg for op, arg in zip(code.ops, code.args) if op in JUMPS}
    line_before = 0
    for i, (op, arg, span) in enumerate(zip(code.ops, code.args, code.spans)):
        line, _ = code.source.position(span.start)
        where = f"{line:>4}" if line != line_before else "   |"
        line_before = line
        match op:
            case Op.CONST | Op.CLOSURE:
                value = code.constants[arg]
                shown = f"<{value.name}>" if isinstance(value, Code) else repr(value)
            case Op.LOAD_GLOBAL | Op.STORE_GLOBAL | Op.LOAD_NATIVE | Op.FIELD | Op.SET_FIELD:
                shown = code.names[arg]
            case Op.INVOKE:
                shown = f"{code.names[arg >> 8]}/{arg & 0xFF}"
            case _ if op in JUMPS:
                shown = f"-> {arg}"
            case Op.LOAD | Op.STORE | Op.LOAD_CELL | Op.STORE_CELL | Op.CELL | Op.BOX | Op.LOAD_CAPTURE | Op.STORE_CAPTURE \
                    | Op.LIST | Op.MAP | Op.TEXT | Op.CALL | Op.UNPACK | Op.RANGE:
                shown = str(arg)
            case Op.DEFAULT:
                shown = f"{arg & 0xFF} -> {arg >> 8}"
            case _:
                shown = ""
        yield f"{where} {'>' if i in targets else ' '}{i:>4}  {op.name.lower():<14} {shown}".rstrip()
