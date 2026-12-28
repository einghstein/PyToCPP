"""Tokens to a syntax tree: statements by recursive descent, expressions by precedence."""
from __future__ import annotations

from typing import Callable, Optional

from . import nodes as n
from .lexer import Lexer
from .source import Source, Span, SyntaxProblem
from .tokens import Comment, Kind, Token

# operator -> how tightly it binds to the left and to the right
_BINARY: dict[str, tuple[int, int]] = {
    "?": (2, 1), "|>": (4, 5), "or": (6, 7), "and": (8, 9),
    "==": (10, 11), "!=": (10, 11),
    "<": (12, 13), "<=": (12, 13), ">": (12, 13), ">=": (12, 13), "in": (12, 13),
    "..": (14, 15), "..=": (14, 15),
    "+": (16, 17), "-": (16, 17),
    "*": (18, 19), "/": (18, 19), "//": (18, 19), "%": (18, 19),
    "**": (23, 22),
}
_PREFIX = {"not": 9, "-": 21}
_POSTFIX = 30


class Parser:
    def __init__(self, source: Source, start: int = 0, end: int = -1) -> None:
        self.source = source
        self.lexer = Lexer(source, start, end)
        self.tokens = list(self.lexer)
        self.at = 0
        self.functions = 0          # how many functions are open
        self.loops = 0              # loops of the innermost one
        self.statements: dict[str, Callable[[], n.Stmt]] = {
            "let": self.let, "const": self.let, "fn": self.define, "record": self.record, "import": self.import_,
            "if": self.if_, "while": self.while_, "for": self.for_, "return": self.return_,
            "break": self.leave, "continue": self.leave, "throw": self.throw, "try": self.try_,
        }

    @property
    def comments(self) -> list[Comment]:
        return self.lexer.comments

    # -- tokens ---------------------------------------------------------------
    @property
    def token(self) -> Token:
        return self.tokens[self.at]

    def next(self) -> Token:
        token = self.tokens[self.at]
        if token.kind is not Kind.END:
            self.at += 1
        return token

    def accept(self, *texts: str) -> Optional[Token]:
        return self.next() if self.token.is_(*texts) else None

    def expect(self, text: str, why: str = "") -> Token:
        if (token := self.accept(text)) is not None:
            return token
        raise self.unexpected(f"'{text}'" + (f" {why}" if why else ""))

    def unexpected(self, wanted: str) -> SyntaxProblem:
        return SyntaxProblem(f"expected {wanted}, found {self.token}", self.token.span, self.source)

    def skip_lines(self) -> None:
        while self.token.kind is Kind.NEWLINE:
            self.next()

    def follows(self, word: str) -> bool:
        """Takes ``word``, also from the next line."""
        if self.token.kind is Kind.NEWLINE and self.tokens[self.at + 1].is_(word):
            self.next()
        return self.accept(word) is not None

    def name(self, what: str) -> n.Name:
        if self.token.kind is not Kind.NAME:
            hint = "this word belongs to the language" if self.token.kind is Kind.KEYWORD else ""
            problem = self.unexpected(what)
            problem.hint = hint
            raise problem
        token = self.next()
        return n.Name(token.span, token.text)

    # -- statements -----------------------------------------------------------
    def program(self) -> n.Block:
        body: list[n.Stmt] = []
        self.skip_lines()
        while self.token.kind is not Kind.END:
            body.append(self.statement())
            self.skip_lines()
        return n.Block(Span(0, len(self.source.text)), body)

    def statement(self) -> n.Stmt:
        parse = self.statements.get(self.token.text) if self.token.kind is Kind.KEYWORD else None
        if parse is not None and not (self.token.text == "fn" and self.tokens[self.at + 1].text == "("):
            made = parse()
        else:
            made = self.simple()
        if self.token.kind not in (Kind.NEWLINE, Kind.END) and not self.token.is_("}", ";"):
            raise self.unexpected("the end of the statement")
        self.accept(";")
        return made

    def block(self) -> n.Block:
        start = self.expect("{").span
        body: list[n.Stmt] = []
        self.skip_lines()
        while not self.token.is_("}"):
            if self.token.kind is Kind.END:
                raise SyntaxProblem("this block has no end", start, self.source, "add a closing }")
            body.append(self.statement())
            self.skip_lines()
        return n.Block(start.to(self.next().span), body)

    def let(self) -> n.Stmt:
        word = self.next()
        names = [self.name("a name")]
        while self.accept(","):
            names.append(self.name("a name"))
        self.expect("=", "and a value")
        value = self.expression()
        return n.Let(word.span.to(value.span), names, value, word.text == "const")

    def simple(self) -> n.Stmt:
        """An expression, or an assignment to one."""
        target = self.expression()
        op = self.accept("=", "+=", "-=", "*=", "/=", "%=")
        if op is None:
            return n.Do(target.span, target)
        match target:
            case n.Name() | n.Index() | n.Field():
                value = self.expression()
                return n.Assign(target.span.to(value.span), target, op.text[:-1], value)
            case n.Literal() | n.Template():
                raise SyntaxProblem("a value cannot be assigned to", target.span, self.source, "compare with ==")
            case _:
                raise SyntaxProblem("cannot assign to this expression", target.span, self.source)

    def define(self) -> n.Stmt:
        start = self.expect("fn").span
        name = self.name("the function's name")
        function = self.function(start, name.name)
        return n.Define(function.span, name, function)

    def function(self, start: Span, name: str) -> n.Function:
        params = self.parameters("(", ")")
        saved, self.loops = self.loops, 0
        self.functions += 1
        short = self.accept("=>") is not None
        if short:
            value = self.expression()
            body = n.Block(value.span, [n.Return(value.span, value)])
        else:
            body = self.block()
        self.functions -= 1
        self.loops = saved
        return n.Function(start.to(body.span), name, params, body, short)

    def parameters(self, opening: str, closing: str) -> list[n.Parameter]:
        params: list[n.Parameter] = []
        self.expect(opening)
        while not self.token.is_(closing):
            name = self.name("a parameter")
            if any(p.name == name.name for p in params):
                raise SyntaxProblem(f"two parameters are called '{name.name}'", name.span, self.source)
            default = self.expression() if self.accept("=") else None
            if default is None and params and params[-1].default is not None:
                raise SyntaxProblem(f"'{name.name}' needs a default value, too", name.span, self.source)
            params.append(n.Parameter(name.name, name.span, default))
            if not self.accept(","):
                break
        self.expect(closing)
        return params

    def record(self) -> n.Stmt:
        start = self.next().span
        name = self.name("the record's name")
        fields = self.parameters("(", ")")
        methods: list[n.Function] = []
        end = self.tokens[self.at - 1].span
        if self.accept("{"):
            self.skip_lines()
            while not self.token.is_("}"):
                begin = self.expect("fn", "or '}'").span
                method = self.name("the method's name").name
                if any(m.name == method for m in methods):
                    raise SyntaxProblem(f"two methods are called '{method}'", begin, self.source)
                methods.append(self.function(begin, method))
                self.skip_lines()
            end = self.next().span
        return n.RecordType(start.to(end), name, fields, methods)

    def import_(self) -> n.Stmt:
        start = self.next().span
        if self.token.kind is not Kind.STRING:
            raise self.unexpected('a file name such as "lists.pb"')
        path = str(self.next().value)
        self.expect("as", "and a name")
        name = self.name("a name")
        return n.Import(start.to(name.span), path, name)

    def if_(self) -> n.Stmt:
        start = self.next().span
        branches = [(self.expression(), self.block())]
        while self.follows("elif"):
            branches.append((self.expression(), self.block()))
        otherwise = self.block() if self.follows("else") else None
        end = otherwise.span if otherwise is not None else branches[-1][1].span
        return n.If(start.to(end), branches, otherwise)

    def body(self) -> n.Block:
        self.loops += 1
        block = self.block()
        self.loops -= 1
        return block

    def while_(self) -> n.Stmt:
        start = self.next().span
        test = self.expression()
        body = self.body()
        return n.While(start.to(body.span), test, body)

    def for_(self) -> n.Stmt:
        start = self.next().span
        names = [self.name("a name")]
        while self.accept(","):
            names.append(self.name("a name"))
        self.expect("in")
        items = self.expression()
        body = self.body()
        return n.For(start.to(body.span), names, items, body)

    def return_(self) -> n.Stmt:
        word = self.next()
        if not self.functions:
            raise SyntaxProblem("'return' outside a function", word.span, self.source)
        if self.token.kind in (Kind.NEWLINE, Kind.END) or self.token.is_("}", ";"):
            return n.Return(word.span)
        value = self.expression()
        return n.Return(word.span.to(value.span), value)

    def leave(self) -> n.Stmt:
        word = self.next()
        if not self.loops:
            raise SyntaxProblem(f"'{word.text}' outside a loop", word.span, self.source)
        return n.Leave(word.span, word.text)

    def throw(self) -> n.Stmt:
        start = self.next().span
        value = self.expression()
        return n.Throw(start.to(value.span), value)

    def try_(self) -> n.Stmt:
        start = self.next().span
        body = self.block()
        if not self.follows("catch"):
            raise self.unexpected("'catch'")
        name = self.name("a name for the error")
        handler = self.block()
        return n.Try(start.to(handler.span), body, name, handler)

    # -- expressions ----------------------------------------------------------
    def expression(self, least: int = 0) -> n.Expr:
        left = self.prefix()
        while True:
            if self.token.kind is Kind.NEWLINE and self.tokens[self.at + 1].is_(".", "|>"):
                self.next()                                   # a chain goes on in the next line
            token = self.token
            if token.kind not in (Kind.SYMBOL, Kind.KEYWORD):
                return left
            if token.text in ("(", "[", ".") and least <= _POSTFIX:
                left = self.postfix(left)
                continue
            power = _BINARY.get(token.text)
            if power is None or power[0] < least:
                return left
            self.next()
            left = self.infix(left, token, power[1])

    def infix(self, left: n.Expr, token: Token, right: int) -> n.Expr:
        op = token.text
        if op == "?":
            yes = self.expression()
            self.expect(":", "and the other value")
            no = self.expression(right)
            return n.Choice(left.span.to(no.span), left, yes, no)
        value = self.expression(right)
        span = left.span.to(value.span)
        match op:
            case "and" | "or":
                return n.Logical(span, op, left, value)
            case ".." | "..=":
                return n.RangeOf(span, left, value, op == "..=")
            case "|>":                                        # x |> f(y) is f(x, y)
                if isinstance(value, n.Call):
                    return n.Call(span, value.callee, [left, *value.args], True)
                return n.Call(span, value, [left], True)
        return n.Binary(span, op, left, value)

    def postfix(self, left: n.Expr) -> n.Expr:
        token = self.next()
        if token.text == ".":
            if self.token.kind not in (Kind.NAME, Kind.KEYWORD):
                raise self.unexpected("a name after '.'")
            word = self.next()
            return n.Field(left.span.to(word.span), left, word.text)
        if token.text == "(":
            args = self.items(")")
            if len(args) > 200:
                raise SyntaxProblem("more than 200 arguments", token.span, self.source)
            return n.Call(left.span.to(self.tokens[self.at - 1].span), left, args)
        index = self.expression()
        return n.Index(left.span.to(self.expect("]").span), left, index)

    def items(self, closing: str) -> list[n.Expr]:
        found: list[n.Expr] = []
        while not self.token.is_(closing):
            found.append(self.expression())
            if not self.accept(","):
                break
        self.expect(closing)
        return found

    def prefix(self) -> n.Expr:
        token = self.next()
        match token:
            case Token(kind=Kind.INT | Kind.FLOAT | Kind.STRING):
                return n.Literal(token.span, token.value)
            case Token(kind=Kind.TEMPLATE):
                return self.template(token)
            case Token(kind=Kind.NAME, text=text):
                return n.Name(token.span, text)
            case Token(kind=Kind.KEYWORD, text="true" | "false"):
                return n.Literal(token.span, token.text == "true")
            case Token(kind=Kind.KEYWORD, text="nil"):
                return n.Literal(token.span, None)
            case Token(kind=Kind.KEYWORD, text="fn"):
                return self.function(token.span, "fn")
            case Token(kind=Kind.KEYWORD | Kind.SYMBOL, text="not" | "-" as op):
                operand = self.expression(_PREFIX[op])
                return n.Unary(token.span.to(operand.span), op, operand)
            case Token(kind=Kind.SYMBOL, text="("):
                inner = self.expression()
                end = self.expect(")")
                inner.span = token.span.to(end.span)
                return inner
            case Token(kind=Kind.SYMBOL, text="["):
                items = self.items("]")
                return n.ListOf(token.span.to(self.tokens[self.at - 1].span), items)
            case Token(kind=Kind.SYMBOL, text="{"):
                return self.map(token.span)
        self.at -= token.kind is not Kind.END
        raise self.unexpected("a value")

    def map(self, start: Span) -> n.Expr:
        pairs: list[tuple[n.Expr, n.Expr]] = []
        self.skip_lines()
        while not self.token.is_("}"):
            key = self.expression(3)
            self.expect(":", "and a value")
            pairs.append((key, self.expression()))
            self.skip_lines()
            if not self.accept(","):
                break
            self.skip_lines()
        return n.MapOf(start.to(self.expect("}").span), pairs)

    def template(self, token: Token) -> n.Expr:
        parts: list[n.Expr] = []
        for part in token.value:
            if isinstance(part, str):
                parts.append(n.Literal(token.span, part))
            elif isinstance(part, Span):
                inner = Parser(self.source, part.start, part.end)
                inner.functions = self.functions
                parts.append(inner.expression())
                inner.skip_lines()
                if inner.token.kind is not Kind.END:
                    raise inner.unexpected("'}'")
        return n.Template(token.span, parts)


def parse(source: Source) -> n.Block:
    return Parser(source).program()
