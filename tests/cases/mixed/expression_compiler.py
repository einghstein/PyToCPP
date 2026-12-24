"""An expression language: tokenizer, parser, optimizer, compiler and stack machine."""
from __future__ import annotations
import re
from abc import ABC, abstractmethod
from collections import OrderedDict
from dataclasses import dataclass
from functools import reduce, singledispatch
import operator
from typing import Callable, NamedTuple, Union

Number = Union[int, float]


class Token(NamedTuple):
    kind: str
    text: str
    pos: int


TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_]\w*)|(?P<op>\*\*|<=|>=|==|!=|[-+*/%()<>,?:=]))")


class ParseError(ValueError):
    def __init__(self, message: str, pos: int):
        super().__init__(message, pos)
        self.message, self.pos = message, pos

    def __str__(self):
        return f"{self.message} at column {self.pos + 1}"


def tokenize(source: str) -> list[Token]:
    tokens, pos = [], 0
    source = source.rstrip()
    while pos < len(source):
        m = TOKEN.match(source, pos)
        if not m:
            raise ParseError(f"unexpected {source[pos]!r}", pos)
        kind = m.lastgroup
        tokens.append(Token(kind, m[kind], m.start(kind)))
        pos = m.end()
    tokens.append(Token("end", "", len(source)))
    return tokens


class Node(ABC):
    @abstractmethod
    def compile(self, code: list[tuple]) -> None: ...

    def children(self) -> list[Node]:
        return []


@dataclass(eq=True)
class Num(Node):
    value: Number

    def compile(self, code):
        code.append(("push", self.value))


@dataclass
class Var(Node):
    name: str

    def compile(self, code):
        code.append(("load", self.name))


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node

    def compile(self, code):
        self.left.compile(code)
        self.right.compile(code)
        code.append(("binary", self.op))

    def children(self):
        return [self.left, self.right]


@dataclass
class Negate(Node):
    inner: Node

    def compile(self, code):
        self.inner.compile(code)
        code.append(("neg",))

    def children(self):
        return [self.inner]


@dataclass
class Choice(Node):
    test: Node
    yes: Node
    no: Node

    def compile(self, code):
        self.test.compile(code)
        jump = len(code)
        code.append(("nothing",))
        self.yes.compile(code)
        skip = len(code)
        code.append(("nothing",))
        code[jump] = ("jump_false", len(code))
        self.no.compile(code)
        code[skip] = ("jump", len(code))

    def children(self):
        return [self.test, self.yes, self.no]


@dataclass
class Call(Node):
    name: str
    args: list[Node]

    def compile(self, code):
        for a in self.args:
            a.compile(code)
        code.append(("call", self.name, len(self.args)))

    def children(self):
        return self.args


OPS: dict[str, Callable] = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv,
                            "%": operator.mod, "**": operator.pow, "<": operator.lt, ">": operator.gt,
                            "<=": operator.le, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
LEVELS = [["==", "!="], ["<", ">", "<=", ">="], ["+", "-"], ["*", "/", "%"]]


class Parser:
    def __init__(self, source: str):
        self.tokens = tokenize(source)
        self.at = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.at]

    def take(self, *texts: str) -> str | None:
        if self.current.kind == "op" and self.current.text in texts:
            self.at += 1
            return self.tokens[self.at - 1].text
        return None

    def expect(self, text: str) -> None:
        if not self.take(text):
            raise ParseError(f"expected {text!r}, got {self.current.text or 'the end'!r}", self.current.pos)

    def parse(self) -> Node:
        tree = self.choice()
        if self.current.kind != "end":
            raise ParseError(f"unexpected {self.current.text!r}", self.current.pos)
        return tree

    def choice(self) -> Node:
        test = self.level(0)
        if self.take("?"):
            yes = self.choice()
            self.expect(":")
            return Choice(test, yes, self.choice())
        return test

    def level(self, n: int) -> Node:
        if n == len(LEVELS):
            return self.power()
        left = self.level(n + 1)
        while op := self.take(*LEVELS[n]):
            left = Binary(op, left, self.level(n + 1))
        return left

    def power(self) -> Node:
        base = self.unary()
        return Binary("**", base, self.power()) if self.take("**") else base

    def unary(self) -> Node:
        return Negate(self.unary()) if self.take("-") else self.atom()

    def atom(self) -> Node:
        token = self.current
        self.at += 1
        if token.kind == "num":
            return Num(float(token.text) if "." in token.text else int(token.text))
        if token.kind == "name":
            if not self.take("("):
                return Var(token.text)
            args = []
            if not self.take(")"):
                args.append(self.choice())
                while self.take(","):
                    args.append(self.choice())
                self.expect(")")
            return Call(token.text, args)
        if token.text == "(":
            inner = self.choice()
            self.expect(")")
            return inner
        raise ParseError(f"unexpected {token.text or 'end'!r}", token.pos)


@singledispatch
def fold(node: Node) -> Node:
    return node


@fold.register
def _(node: Binary) -> Node:
    left, right = fold(node.left), fold(node.right)
    if isinstance(left, Num) and isinstance(right, Num):
        try:
            return Num(OPS[node.op](left.value, right.value))
        except ZeroDivisionError:
            pass
    if node.op in "+-" and right == Num(0):
        return left
    return Binary(node.op, left, right)


@fold.register
def _(node: Negate) -> Node:
    inner = fold(node.inner)
    return Num(-inner.value) if isinstance(inner, Num) else Negate(inner)


@fold.register(Call)
def _(node):
    return Call(node.name, [fold(a) for a in node.args])


@fold.register(Choice)
def _(node):
    test = fold(node.test)
    if isinstance(test, Num):
        return fold(node.yes if test.value else node.no)
    return Choice(test, fold(node.yes), fold(node.no))


class Machine:
    functions = {"max": max, "min": min, "abs": abs, "sum": lambda *xs: reduce(operator.add, xs, 0),
                 "len": lambda *xs: len(xs)}

    def __init__(self, **variables: Number):
        self.variables = dict(variables)
        self.steps = 0

    def run(self, code: list[tuple]) -> Number:
        stack: list[Number] = []
        at = 0
        while at < len(code):
            name, *operands = code[at]
            at += 1
            self.steps += 1
            if name == "push":
                stack.append(operands[0])
            elif name == "load":
                stack.append(self.variables[operands[0]])
            elif name == "binary":
                right = stack.pop()
                stack.append(OPS[operands[0]](stack.pop(), right))
            elif name == "neg":
                stack.append(-stack.pop())
            elif name == "jump":
                at = operands[0]
            elif name == "jump_false":
                if not stack.pop():
                    at = operands[0]
            elif name == "call":
                function, count = operands
                args = [stack.pop() for _ in range(count)][::-1]
                stack.append(self.functions[function](*args))
        return stack.pop()


def size(node: Node) -> int:
    return 1 + sum(size(c) for c in node.children())


def main():
    machine = Machine(x=7, y=2.5, zero=0)
    for source in ["1 + 2 * 3", "2 ** 3 ** 2", "-x + 10 % 4", "(x + 0) * (3 - 1)", "x > 3 ? y : 1 / 0",
                   "max(x, y, 3 * 3) - min(4, 2)", "sum(1, 2, x) == 10 ? len(1, 2) : 0", "7 / 2 - 0.5", "sum()",
                   "1 < 2 ? 5 : x", "x / zero", "nope + 1", "2 +", "a $ b", "(1, 2)", "f(1", "max(1, 2"]:
        try:
            tree = Parser(source).parse()
            small = fold(tree)
            code: list[tuple] = []
            small.compile(code)
            print(f"{source:<36} {machine.run(code)!r:>8}  nodes {size(tree)} -> {size(small)}")
        except ParseError as e:
            print(f"{source:<36} {type(e).__name__}: {e}")
        except (ZeroDivisionError, KeyError) as e:
            print(f"{source:<36} {type(e).__name__}: {e}")
    print(machine.steps, Parser("a+b*2").parse())
    counts = OrderedDict()
    for t in tokenize("a + a * (b - 1)"):
        counts[t.kind] = counts.get(t.kind, 0) + 1
    counts.move_to_end("op")
    print(counts, tokenize("x1")[0]._replace(pos=9), Token("a", "b", 1)._asdict())


main()
