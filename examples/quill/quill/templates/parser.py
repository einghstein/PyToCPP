"""Builds the statements of a template from its tokens."""
from __future__ import annotations

from typing import Callable, NoReturn, Optional

from ..errors import TemplateSyntaxError
from . import nodes as n
from .filters import FILTERS, TESTS
from .lexer import Kind, Token, tokenize

# Binary operators from the loosest to the tightest.
_LEVELS: list[tuple[str, ...]] = [
    ("==", "!=", "<", "<=", ">", ">=", "in", "not in"),
    ("~",),
    ("+", "-"),
    ("*", "/", "//", "%"),
]
_CONSTANTS = {"true": True, "false": False, "none": None, "True": True, "False": False, "None": None}


class Parser:
    def __init__(self, source: str, name: str, known_filters: set[str]) -> None:
        self.name = name
        self.known_filters = known_filters | FILTERS.keys()
        self.tokens = list(tokenize(source, name))
        self.at = 0
        self.parent: Optional[str] = None
        self.blocks: dict[str, n.Block] = {}

    # -- tokens
    @property
    def token(self) -> Token:
        return self.tokens[self.at]

    def fail(self, message: str) -> NoReturn:
        raise TemplateSyntaxError(message, path=self.name, line=self.token.line)

    def advance(self) -> Token:
        token = self.token
        self.at += 1
        return token

    def accept(self, *values: str) -> bool:
        if self.token.kind in (Kind.OPERATOR, Kind.NAME) and self.token.value in values:
            self.at += 1
            return True
        return False

    def expect(self, value: str) -> None:
        if not self.accept(value):
            self.fail(f"expected '{value}', found {self.token}")

    def ident(self) -> str:
        if self.token.kind is not Kind.NAME:
            self.fail(f"expected a name, found {self.token}")
        return self.advance().value

    def end_tag(self) -> None:
        if self.token.kind is not Kind.BLOCK_END:
            self.fail(f"unexpected {self.token}")
        self.at += 1

    # -- statements
    def parse(self) -> list[n.Statement]:
        body, _ = self.body()
        return body

    def body(self, *ends: str) -> tuple[list[n.Statement], str]:
        """Statements up to one of the tags in ``ends``, whose name is returned."""
        out: list[n.Statement] = []
        while True:
            token = self.advance()
            match token.kind:
                case Kind.TEXT:
                    out.append(n.Output(token.value))
                case Kind.PRINT:
                    out.append(n.Print(self.expression(), token.line))
                    if self.token.kind is not Kind.PRINT_END:
                        self.fail(f"unexpected {self.token}")
                    self.at += 1
                case Kind.BLOCK:
                    tag = self.ident()
                    if tag in ends:
                        return out, tag
                    handler: Optional[Callable[[], Optional[n.Statement]]] = getattr(self, "tag_" + tag, None)
                    if handler is None:
                        self.at -= 1
                        self.fail(f"unknown tag '{tag}'" + (f", expected '{ends[-1]}'" if ends else ""))
                    statement = handler()
                    if statement is not None:
                        out.append(statement)
                case Kind.END if ends:
                    self.at -= 1
                    self.fail(f"'{ends[-1]}' is missing")
                case Kind.END:
                    return out, ""
                case _:
                    self.fail(f"unexpected {token}")

    def tag_if(self) -> n.Statement:
        branches = []
        tag = "elif"
        while tag == "elif":
            test = self.expression()
            self.end_tag()
            body, tag = self.body("elif", "else", "endif")
            branches.append((test, body))
        otherwise: list[n.Statement] = []
        if tag == "else":
            self.end_tag()
            otherwise, _ = self.body("endif")
        self.end_tag()
        return n.If(branches, otherwise)

    def tag_for(self) -> n.Statement:
        line = self.token.line
        names = [self.ident()]
        while self.accept(","):
            names.append(self.ident())
        self.expect("in")
        source = self.disjunction()
        test = self.disjunction() if self.accept("if") else None
        self.end_tag()
        body, tag = self.body("else", "endfor")
        otherwise: list[n.Statement] = []
        if tag == "else":
            self.end_tag()
            otherwise, _ = self.body("endfor")
        self.end_tag()
        return n.For(names, source, test, body, otherwise, line)

    def tag_set(self) -> n.Statement:
        name = self.ident()
        self.expect("=")
        value = self.expression()
        self.end_tag()
        return n.Set(name, value)

    def tag_block(self) -> n.Statement:
        name = self.ident()
        if name in self.blocks:
            self.fail(f"block '{name}' is defined twice")
        self.end_tag()
        block = self.blocks[name] = n.Block(name, [])
        block.body, _ = self.body("endblock")
        self.accept(name)
        self.end_tag()
        return block

    def tag_extends(self) -> None:
        if self.parent is not None:
            self.fail("a template extends only one other")
        if self.token.kind is not Kind.STRING:
            self.fail("extends needs the name of a template in quotes")
        self.parent = self.advance().value
        self.end_tag()

    def tag_include(self) -> n.Statement:
        line = self.token.line
        name = self.expression()
        self.end_tag()
        return n.Include(name, line)

    def tag_macro(self) -> n.Statement:
        name = self.ident()
        params: list[tuple[str, Optional[n.Expr]]] = []
        self.expect("(")
        while not self.accept(")"):
            param = self.ident()
            params.append((param, self.expression() if self.accept("=") else None))
            if not self.accept(",") and self.token.value != ")":
                self.fail(f"unexpected {self.token}")
        self.end_tag()
        body, _ = self.body("endmacro")
        self.end_tag()
        return n.Macro(name, params, body)

    # -- expressions
    def expression(self) -> n.Expr:
        value = self.disjunction()
        if self.accept("if"):
            test = self.disjunction()
            return n.Conditional(test, value, self.expression() if self.accept("else") else None)
        return value

    def disjunction(self) -> n.Expr:
        left = self.conjunction()
        while self.accept("or"):
            left = n.Binary("or", left, self.conjunction(), self.token.line)
        return left

    def conjunction(self) -> n.Expr:
        left = self.negation()
        while self.accept("and"):
            left = n.Binary("and", left, self.negation(), self.token.line)
        return left

    def negation(self) -> n.Expr:
        return n.Unary("not", self.negation()) if self.accept("not") else self.binary(0)

    def binary(self, level: int) -> n.Expr:
        if level == len(_LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while True:
            line = self.token.line
            sign = self.token.value
            if self.token.kind not in (Kind.OPERATOR, Kind.NAME):
                return left
            if level == 0 and sign == "is":
                self.advance()
                negated = self.accept("not")
                name = self.ident()
                if name not in TESTS:
                    self.fail(f"unknown test '{name}'")
                left = n.Test(left, name, negated)
                continue
            if level == 0 and sign == "not" and self.tokens[self.at + 1].value == "in":
                self.advance()
                sign = "not in"
            if sign not in _LEVELS[level]:
                return left
            self.advance()
            left = n.Binary(sign, left, self.binary(level + 1), line)

    def unary(self) -> n.Expr:
        if self.accept("-"):
            return n.Unary("-", self.unary())
        base = self.postfix(self.primary())
        if self.accept("**"):
            return n.Binary("**", base, self.unary(), self.token.line)
        return base

    def postfix(self, value: n.Expr) -> n.Expr:
        while True:
            line = self.token.line
            if self.accept("."):
                value = n.Attribute(value, self.ident(), line)
            elif self.accept("["):
                value = self.subscript(value, line)
            elif self.accept("("):
                value = n.Call(value, *self.arguments(), line)
            elif self.accept("|"):
                name = self.ident()
                if name not in self.known_filters:
                    self.fail(f"unknown filter '{name}'")
                args = self.arguments()[0] if self.accept("(") else []
                value = n.Filter(value, name, args, line)
            else:
                return value

    def subscript(self, value: n.Expr, line: int) -> n.Expr:
        start = None if self.token.value == ":" else self.expression()
        if self.accept(":"):
            stop = None if self.token.value == "]" else self.expression()
            self.expect("]")
            return n.Slice(value, start, stop)
        assert start is not None
        self.expect("]")
        return n.Item(value, start, line)

    def arguments(self) -> tuple[list[n.Expr], dict[str, n.Expr]]:
        args: list[n.Expr] = []
        kwargs: dict[str, n.Expr] = {}
        while not self.accept(")"):
            if self.token.kind is Kind.NAME and self.tokens[self.at + 1].value == "=":
                name = self.ident()
                self.advance()
                kwargs[name] = self.expression()
            elif kwargs:
                self.fail("arguments without a name come first")
            else:
                args.append(self.expression())
            if not self.accept(",") and self.token.value != ")":
                self.fail(f"unexpected {self.token}")
        return args, kwargs

    def primary(self) -> n.Expr:
        token = self.advance()
        match token:
            case Token(Kind.NUMBER, value):
                return n.Literal(float(value) if "." in value else int(value))
            case Token(Kind.STRING, value):
                return n.Literal(value)
            case Token(Kind.NAME, value) if value in _CONSTANTS:
                return n.Literal(_CONSTANTS[value])
            case Token(Kind.NAME, value, line):
                return n.Name(value, line)
            case Token(Kind.OPERATOR, "("):
                value = self.expression()
                self.expect(")")
                return value
            case Token(Kind.OPERATOR, "["):
                items = []
                while not self.accept("]"):
                    items.append(self.expression())
                    if not self.accept(",") and self.token.value != "]":
                        self.fail(f"unexpected {self.token}")
                return n.ListExpr(items)
            case Token(Kind.OPERATOR, "{"):
                pairs = []
                while not self.accept("}"):
                    key = self.expression()
                    self.expect(":")
                    pairs.append((key, self.expression()))
                    if not self.accept(",") and self.token.value != "}":
                        self.fail(f"unexpected {self.token}")
                return n.DictExpr(pairs)
        self.at -= 1
        self.fail(f"unexpected {token}")
