"""Writes a program again, neatly.  Comments and single empty lines stay."""
from __future__ import annotations

import io
from collections import deque
from textwrap import indent

from . import nodes as n
from .parser import _BINARY, Parser
from .source import Source
from .values import show

_WIDTH = 100


class Formatter:
    def __init__(self, source: Source) -> None:
        self.source = source
        parser = Parser(source)
        self.tree = parser.program()
        self.comments = deque(parser.comments)
        self.out = io.StringIO()
        self.depth = 0

    def format(self) -> str:
        self.statements(self.tree.body, len(self.source.text))
        return self.out.getvalue()

    def line(self, text: str) -> None:
        self.out.write(indent(text, "    " * self.depth, lambda line: bool(line.strip())) + "\n")

    def row(self, offset: int) -> int:
        return self.source.position(offset)[0]

    # -- statements -----------------------------------------------------------
    def statements(self, body: list[n.Stmt], end: int) -> None:
        last = -1                                             # the row where the statement before ended
        for stmt in body:
            last = self.comments_before(stmt.span.start, last)
            if last >= 0 and self.row(stmt.span.start) > last + 1:
                self.out.write("\n")
            before = self.out.tell()
            self.stmt(stmt)
            last = self.row(max(stmt.span.start, stmt.span.end - 1))
            if self.comments and not self.comments[0].alone and self.row(self.comments[0].span.start) == last:
                comment = self.comments.popleft()
                text = self.out.getvalue()
                self.out.seek(before)
                self.out.truncate()
                self.out.write(f"{text[before:-1]}  # {comment.text}\n")
        self.comments_before(end, last)

    def comments_before(self, offset: int, last: int) -> int:
        while self.comments and self.comments[0].span.start < offset:
            comment = self.comments.popleft()
            row = self.row(comment.span.start)
            if last >= 0 and row > last + 1:
                self.out.write("\n")
            self.line(f"# {comment.text}".rstrip())
            last = row
        return last

    def inside(self, block: n.Block) -> None:
        self.depth += 1
        self.statements(block.body, block.span.end - 1)
        self.depth -= 1

    def body(self, head: str, block: n.Block) -> None:
        short = self.short_block(block)
        if short and len(head) + len(short) + 4 * self.depth < _WIDTH:
            return self.line(f"{head} {short}")
        self.line(f"{head} {{")
        self.inside(block)
        self.line("}")

    def short_block(self, block: n.Block) -> str:
        """`{ x += 1 }` if it was written in one row, else nothing."""
        if len(block.body) > 1 or self.waiting(block.span.end) or self.row(block.span.start) != self.row(block.span.end):
            return ""
        if not block.body:
            return "{}"
        out, depth = self.out, self.depth
        self.out, self.depth = io.StringIO(), 0
        self.stmt(block.body[0])
        text = self.out.getvalue().strip()
        self.out, self.depth = out, depth
        return "" if "\n" in text else f"{{ {text} }}"

    def stmt(self, stmt: n.Stmt) -> None:
        match stmt:
            case n.Let(names=names, value=value, constant=constant):
                self.line(f"{'const' if constant else 'let'} {self.names(names)} = {self.top(value)}")
            case n.Assign(target=target, op=op, value=value):
                self.line(f"{self.expr(target)} {op}= {self.top(value)}")
            case n.Do(value=value):
                self.line(self.top(value))
            case n.Define(function=function):
                self.function(f"fn {function.name}", function)
            case n.RecordType(name=name, fields=fields, methods=methods):
                head = f"record {name.name}({self.params(fields)})"
                if not methods:
                    return self.line(head)
                self.line(head + " {")
                self.depth += 1
                last = -1
                for method in methods:
                    last = self.comments_before(method.span.start, last)
                    if last >= 0 and self.row(method.span.start) > last + 1:
                        self.out.write("\n")
                    self.function(f"fn {method.name}", method)
                    last = self.row(method.span.end - 1)
                self.comments_before(stmt.span.end - 1, last)
                self.depth -= 1
                self.line("}")
            case n.If(branches=branches, otherwise=otherwise):
                blocks = [(f"{'if' if i == 0 else 'elif'} {self.expr(t)}", b) for i, (t, b) in enumerate(branches)]
                if otherwise is not None:
                    blocks.append(("else", otherwise))
                shorts = [self.short_block(block) for _, block in blocks]
                line = " ".join(f"{word} {short}" for (word, _), short in zip(blocks, shorts))
                if all(shorts) and len(line) + 4 * self.depth <= _WIDTH:
                    return self.line(line)
                for i, (word, block) in enumerate(blocks):
                    self.line(("} " if i else "") + word + " {")
                    self.inside(block)
                self.line("}")
            case n.While(test=test, body=body):
                self.body(f"while {self.expr(test)}", body)
            case n.For(names=names, items=items, body=body):
                self.body(f"for {self.names(names)} in {self.expr(items)}", body)
            case n.Import(path=path, name=name):
                self.line(f"import {show(path, True)} as {name.name}")
            case n.Return(value=value):
                self.line("return" if value is None else f"return {self.top(value)}")
            case n.Leave(word=word):
                self.line(word)
            case n.Throw(value=value):
                self.line(f"throw {self.top(value)}")
            case n.Try(body=body, name=name, handler=handler):
                first, second = self.short_block(body), self.short_block(handler)
                line = f"try {first} catch {name.name} {second}"
                if first and second and len(line) + 4 * self.depth <= _WIDTH:
                    return self.line(line)
                self.line("try {")
                self.inside(body)
                self.line(f"}} catch {name.name} {{")
                self.inside(handler)
                self.line("}")
            case _:
                raise NotImplementedError(type(stmt).__name__)

    def function(self, head: str, function: n.Function) -> None:
        head += f"({self.params(function.params)})"
        if function.short:
            self.line(f"{head} => {self.short(function)}")
        else:
            self.body(head, function.body)

    def short(self, function: n.Function) -> str:
        match function.body.body:
            case [n.Return(value=value)] if value is not None:
                return self.top(value)
        raise AssertionError("a short function has one value")

    def names(self, names: list[n.Name]) -> str:
        return ", ".join(name.name for name in names)

    def params(self, params: list[n.Parameter]) -> str:
        return ", ".join(p.name if p.default is None else f"{p.name} = {self.expr(p.default)}" for p in params)

    # -- expressions ----------------------------------------------------------
    def top(self, node: n.Expr) -> str:
        """An expression with room for more than one line."""
        text = self.expr(node)
        if len(text) + 4 * self.depth <= _WIDTH or self.written_long(node):
            return text
        match node:
            case n.ListOf(items=items):
                parts, brackets = [self.expr(i) for i in items], "[]"
            case n.MapOf(pairs=pairs):
                parts, brackets = [f"{self.expr(k)}: {self.expr(v)}" for k, v in pairs], "{}"
            case _:
                return text
        return self.over_lines(parts, brackets)

    @staticmethod
    def over_lines(parts: list[str], brackets: str) -> str:
        return f"{brackets[0]}\n" + "".join(indent(part, "    ") + ",\n" for part in parts) + brackets[1]

    def written_long(self, node: n.Expr) -> bool:
        return self.row(node.span.start) != self.row(node.span.end)

    def expr(self, node: n.Expr, least: int = 0) -> str:
        """``least`` as in the parser: what binds less gets parentheses."""
        text, power = self.shown(node)
        return f"({text})" if power < least else text

    def shown(self, node: n.Expr) -> tuple[str, int]:
        match node:
            case n.Literal(value=str() as value):
                return self.quoted(value), 40
            case n.Literal(value=value):
                raw = self.source.text[node.span.start:node.span.end].strip("() ")
                return (raw if raw[:1].isdigit() else show(value)), 40
            case n.Name(name=name):
                return name, 40
            case n.Template(parts=parts):
                texts = [show(p.value, True)[1:-1] if isinstance(p, n.Literal) and p.span == node.span else f"{{{self.expr(p)}}}"
                         for p in parts]
                return '"' + "".join(texts) + '"', 40
            case n.ListOf(items=[_, *_] as items) if self.written_long(node):
                return self.over_lines([self.expr(i) for i in items], "[]"), 40
            case n.MapOf(pairs=[_, *_] as pairs) if self.written_long(node):
                return self.over_lines([f"{self.expr(k, 3)}: {self.expr(v)}" for k, v in pairs], "{}"), 40
            case n.ListOf(items=items):
                return "[" + ", ".join(map(self.expr, items)) + "]", 40
            case n.MapOf(pairs=pairs):
                return "{" + ", ".join(f"{self.expr(k, 3)}: {self.expr(v)}" for k, v in pairs) + "}", 40
            case n.RangeOf(low=low, high=high, inclusive=inclusive):
                op = "..=" if inclusive else ".."
                return f"{self.expr(low, 15)}{op}{self.expr(high, 15)}", 14
            case n.Unary(op=op, operand=operand):
                return (f"-{self.expr(operand, 21)}", 21) if op == "-" else (f"not {self.expr(operand, 9)}", 9)
            case n.Binary(op=op, left=left, right=right) | n.Logical(op=op, left=left, right=right):
                left_power, right_power = _BINARY[op]
                least = min(left_power, right_power)
                return f"{self.expr(left, least + (op == '**'))} {op} {self.expr(right, right_power)}", least
            case n.Choice(test=test, yes=yes, no=no):
                return f"{self.expr(test, 3)} ? {self.expr(yes)} : {self.expr(no, 1)}", 1
            case n.Call(callee=callee, args=[first, *rest], piped=True):
                name = self.expr(callee, 30)
                return f"{self.expr(first, 4)} |> {name}" + (f"({', '.join(map(self.expr, rest))})" if rest else ""), 4
            case n.Call(callee=callee, args=args):
                return f"{self.expr(callee, 30)}({', '.join(map(self.expr, args))})", 40
            case n.Index(target=target, index=index):
                return f"{self.expr(target, 30)}[{self.expr(index)}]", 40
            case n.Field(target=target, name=name):
                return f"{self.expr(target, 30)}.{name}", 40
            case n.Function():
                return self.lambda_(node), 0
        raise NotImplementedError(type(node).__name__)

    def quoted(self, value: str) -> str:
        return show(value, True)

    def lambda_(self, node: n.Function) -> str:
        head = f"fn({self.params(node.params)})"
        if node.short:
            return f"{head} => {self.expr_of(node)}"
        if short := self.short_block(node.body):
            return f"{head} {short}"
        out, depth = self.out, self.depth
        self.out, self.depth = io.StringIO(), 1
        self.statements(node.body.body, node.body.span.end - 1)
        inner = self.out.getvalue()
        self.out, self.depth = out, depth
        return f"{head} {{\n{inner}}}"

    def expr_of(self, node: n.Function) -> str:
        last = node.body.body[-1]
        assert isinstance(last, n.Return) and last.value is not None
        return self.expr(last.value)

    def waiting(self, offset: int) -> bool:
        return bool(self.comments) and self.comments[0].span.start < offset


def format_source(source: Source) -> str:
    return Formatter(source).format()
