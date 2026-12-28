"""The syntax tree to bytecode."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import nodes as n
from .code import BINARY, Code, Op
from .optimizer import fold
from .source import Source, Span


@dataclass
class Loop:
    start: int
    has_items: bool                     # an iterator waits on the stack
    tries: int
    exits: list[int] = field(default_factory=list)


@dataclass
class RecordPlan:
    """What the instruction RECORD needs besides the functions on the stack."""

    name: str
    fields: list[str]
    required: int
    methods: list[str]


class Compiler:
    def __init__(self, source: Source, optimize: bool = True) -> None:
        self.source = source
        self.optimize = optimize
        self.code = Code("main", source)
        self.functions: list[n.Function] = []
        self.loops: list[Loop] = []
        self.tries = 0

    def program(self, block: n.Block, slots: int) -> Code:
        self.code.slots = slots
        for stmt in block.body:                               # functions first: they can be used above
            if isinstance(stmt, (n.Define, n.RecordType)):
                self.stmt(stmt)
        for stmt in block.body:
            if not isinstance(stmt, (n.Define, n.RecordType)):
                self.stmt(stmt)
        self.code.emit(Op.NIL, 0, block.span)
        self.code.emit(Op.RETURN, 0, block.span)
        return self.code

    # -- variables ------------------------------------------------------------
    def capture(self, variable: n.Variable) -> int:
        """The place among the captures of the current function, or -1: it is its own variable."""
        if self.functions:
            for i, captured in enumerate(self.functions[-1].captures):
                if captured is variable:
                    return i
        return -1

    def load(self, name: n.Name) -> None:
        variable = name.variable
        if variable is None:
            self.code.emit(Op.LOAD_NATIVE, self.code.name_index(name.name), name.span)
        elif variable.is_global:
            self.code.emit(Op.LOAD_GLOBAL, self.code.name_index(name.name), name.span)
        elif (at := self.capture(variable)) >= 0:
            self.code.emit(Op.LOAD_CAPTURE, at, name.span)
        else:
            self.code.emit(Op.LOAD_CELL if variable.captured else Op.LOAD, variable.slot, name.span)

    def store(self, name: n.Name) -> None:
        variable = name.variable
        assert variable is not None
        if variable.is_global:
            self.code.emit(Op.STORE_GLOBAL, self.code.name_index(name.name), name.span)
        elif (at := self.capture(variable)) >= 0:
            self.code.emit(Op.STORE_CAPTURE, at, name.span)
        else:
            self.code.emit(Op.STORE_CELL if variable.captured else Op.STORE, variable.slot, name.span)

    def cells(self, variables: list[n.Variable]) -> None:
        for variable in variables:
            if variable.captured:
                self.code.emit(Op.CELL, variable.slot, variable.span)

    # -- statements -----------------------------------------------------------
    def block(self, block: n.Block) -> None:
        self.cells(block.variables)
        for stmt in block.body:
            if isinstance(stmt, (n.Define, n.RecordType)):
                self.stmt(stmt)
        for stmt in block.body:
            if not isinstance(stmt, (n.Define, n.RecordType)):
                self.stmt(stmt)

    def stmt(self, stmt: n.Stmt) -> None:
        code = self.code
        match stmt:
            case n.Block():
                self.block(stmt)
            case n.Do(value=value):
                self.expr(value)
                code.emit(Op.POP, 0, stmt.span)
            case n.Let(names=names, value=value):
                self.expr(value)
                self.store_all(names, stmt.span)
            case n.Assign():
                self.assign(stmt)
            case n.If():
                self.if_(stmt)
            case n.While(test=test, body=body):
                start = len(code)
                self.expr(test)
                leave = code.emit(Op.JUMP_IF_FALSE, 0, test.span)
                self.loop(Loop(start, False, self.tries), body)
                code.patch(leave)
                self.finish_loop()
            case n.For():
                self.for_(stmt)
            case n.Define(name=name, function=function):
                self.function(function)
                self.store(name)
            case n.RecordType():
                self.record(stmt)
            case n.Import(path=path, name=name):
                code.emit(Op.IMPORT, code.constant(path), stmt.span)
                self.store(name)
            case n.Return(value=None):
                code.emit(Op.NIL, 0, stmt.span)
                code.emit(Op.RETURN, 0, stmt.span)
            case n.Return(value=value):
                self.expr(value)
                code.emit(Op.RETURN, 0, stmt.span)
            case n.Leave(word=word):
                loop = self.loops[-1]
                for _ in range(self.tries - loop.tries):
                    code.emit(Op.END_TRY, 0, stmt.span)
                if word == "continue":
                    code.emit(Op.JUMP, loop.start, stmt.span)
                else:
                    if loop.has_items:
                        code.emit(Op.POP, 0, stmt.span)
                    loop.exits.append(code.emit(Op.JUMP, 0, stmt.span))
            case n.Throw(value=value):
                self.expr(value)
                code.emit(Op.THROW, 0, stmt.span)
            case n.Try(body=body, name=name, handler=handler):
                attempt = code.emit(Op.TRY, 0, stmt.span)
                self.tries += 1
                self.block(body)
                self.tries -= 1
                code.emit(Op.END_TRY, 0, stmt.span)
                done = code.emit(Op.JUMP, 0, stmt.span)
                code.patch(attempt)
                if name.variable is not None:
                    self.cells([name.variable])
                self.store(name)
                self.block(handler)
                code.patch(done)
            case _:
                raise NotImplementedError(type(stmt).__name__)

    def store_all(self, names: list[n.Name], span: Span) -> None:
        if len(names) > 1:
            self.code.emit(Op.UNPACK, len(names), span)
        for name in names:
            self.store(name)

    def assign(self, stmt: n.Assign) -> None:
        code, target = self.code, stmt.target
        op = BINARY[stmt.op] if stmt.op else None
        match target:
            case n.Name():
                if op is not None:
                    self.load(target)
                self.expr(stmt.value)
                if op is not None:
                    code.emit(op, 0, stmt.span)
                self.store(target)
            case n.Index(target=owner, index=index):
                self.expr(owner)
                self.expr(index)
                if op is not None:
                    code.emit(Op.DUP_TWO, 0, target.span)
                    code.emit(Op.INDEX, 0, target.span)
                self.expr(stmt.value)
                if op is not None:
                    code.emit(op, 0, stmt.span)
                code.emit(Op.SET_INDEX, 0, target.span)
            case n.Field(target=owner, name=name):
                self.expr(owner)
                if op is not None:
                    code.emit(Op.DUP, 0, target.span)
                    code.emit(Op.FIELD, code.name_index(name), target.span)
                self.expr(stmt.value)
                if op is not None:
                    code.emit(op, 0, stmt.span)
                code.emit(Op.SET_FIELD, code.name_index(name), target.span)

    def if_(self, stmt: n.If) -> None:
        ends: list[int] = []
        for test, block in stmt.branches:
            self.expr(test)
            skip = self.code.emit(Op.JUMP_IF_FALSE, 0, test.span)
            self.block(block)
            ends.append(self.code.emit(Op.JUMP, 0, block.span))
            self.code.patch(skip)
        if stmt.otherwise is not None:
            self.block(stmt.otherwise)
        for end in ends:
            self.code.patch(end)

    def loop(self, loop: Loop, body: n.Block) -> None:
        self.loops.append(loop)
        self.block(body)
        self.code.emit(Op.JUMP, loop.start, body.span)

    def finish_loop(self) -> None:
        for leave in self.loops.pop().exits:
            self.code.patch(leave)

    def for_(self, stmt: n.For) -> None:
        self.expr(stmt.items)
        self.code.emit(Op.ITER, 0, stmt.items.span)
        start = self.code.emit(Op.NEXT, 0, stmt.items.span)
        self.cells([name.variable for name in stmt.names if name.variable is not None])
        self.store_all(stmt.names, stmt.items.span)
        self.loop(Loop(start, True, self.tries), stmt.body)
        self.code.patch(start)
        self.finish_loop()

    def record(self, stmt: n.RecordType) -> None:
        plan = RecordPlan(stmt.name.name, [f.name for f in stmt.fields],
                          sum(f.default is None for f in stmt.fields), [m.name for m in stmt.methods])
        for f in stmt.fields:
            if f.default is not None:
                self.expr(f.default)
        for method in stmt.methods:
            self.function(method, extra="self")
        self.code.emit(Op.RECORD, self.code.constant(plan), stmt.name.span)
        self.store(stmt.name)

    # -- expressions ----------------------------------------------------------
    def function(self, node: n.Function, extra: str = "") -> None:
        params = [extra] * bool(extra) + [p.name for p in node.params]
        inner = Code(node.name, self.source, params, len(params) - sum(p.default is not None for p in node.params), node.slots)
        saved = self.code, self.loops, self.tries
        for variable in node.captures:                        # seen from the function around this one
            at = self.capture(variable)
            inner.captures.append((False, at) if at >= 0 else (True, variable.slot))
        self.code, self.loops, self.tries = inner, [], 0
        self.functions.append(node)
        for i, param in enumerate(node.params, len(params) - len(node.params)):
            if param.default is not None:
                given = inner.emit(Op.DEFAULT, i, param.span)
                self.expr(param.default)
                inner.emit(Op.STORE, i, param.span)
                inner.args[given] = len(inner) << 8 | i
            if param.variable is not None and param.variable.captured:
                inner.emit(Op.BOX, param.variable.slot, param.span)
        self.block(node.body)
        inner.emit(Op.NIL, 0, node.span)
        inner.emit(Op.RETURN, 0, node.span)
        self.functions.pop()
        self.code, self.loops, self.tries = saved
        self.code.emit(Op.CLOSURE, self.code.constant(inner), node.span)

    def expr(self, node: Optional[n.Expr]) -> None:
        code = self.code
        if node is not None and self.optimize:
            node = fold(node)
        match node:
            case n.Literal(value=None):
                code.emit(Op.NIL, 0, node.span)
            case n.Literal(value=bool() as value):
                code.emit(Op.TRUE if value else Op.FALSE, 0, node.span)
            case n.Literal(value=value):
                code.emit(Op.CONST, code.constant(value), node.span)
            case n.Name():
                self.load(node)
            case n.Template(parts=parts):
                self.all(parts)
                code.emit(Op.TEXT, len(parts), node.span)
            case n.ListOf(items=items):
                self.all(items)
                code.emit(Op.LIST, len(items), node.span)
            case n.MapOf(pairs=pairs):
                for key, value in pairs:
                    self.expr(key)
                    self.expr(value)
                code.emit(Op.MAP, len(pairs), node.span)
            case n.RangeOf(low=low, high=high, inclusive=inclusive):
                self.all([low, high])
                code.emit(Op.RANGE, int(inclusive), node.span)
            case n.Unary(op=op, operand=operand):
                self.expr(operand)
                code.emit(Op.NEG if op == "-" else Op.NOT, 0, node.span)
            case n.Binary(op=op, left=left, right=right):
                self.all([left, right])
                code.emit(BINARY[op], 0, node.span)
            case n.Logical(op=op, left=left, right=right):
                self.expr(left)
                known = code.emit(Op.AND if op == "and" else Op.OR, 0, node.span)
                self.expr(right)
                code.patch(known)
            case n.Choice(test=test, yes=yes, no=no):
                self.expr(test)
                skip = code.emit(Op.JUMP_IF_FALSE, 0, test.span)
                self.expr(yes)
                done = code.emit(Op.JUMP, 0, yes.span)
                code.patch(skip)
                self.expr(no)
                code.patch(done)
            case n.Call(callee=n.Field(target=target, name=name), args=args):
                self.expr(target)
                self.all(args)
                code.emit(Op.INVOKE, code.name_index(name) << 8 | len(args), node.span)
            case n.Call(callee=callee, args=args):
                self.expr(callee)
                self.all(args)
                code.emit(Op.CALL, len(args), node.span)
            case n.Index(target=target, index=index):
                self.all([target, index])
                code.emit(Op.INDEX, 0, node.span)
            case n.Field(target=target, name=name):
                self.expr(target)
                code.emit(Op.FIELD, code.name_index(name), node.span)
            case n.Function():
                self.function(node)
            case _:
                raise NotImplementedError(type(node).__name__)

    def all(self, nodes: list[n.Expr]) -> None:
        for node in nodes:
            self.expr(node)
