"""An interpreter for a small language: tokenizer, Pratt parser, closures, error positions."""
from __future__ import annotations
import re, sys
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterator, Optional, Union
class T(str, Enum):
    NUM = "num"; STR = "str"; ID = "id"; OP = "op"; KW = "kw"; END = "end"
@dataclass(frozen=True, slots=True)
class Token:
    kind: T
    text: str
    line: int
    col: int
    def __str__(self) -> str: return f"{self.kind.value}:{self.text!r}@{self.line}:{self.col}"
KEYWORDS = frozenset("let fn if else while return true false nil print".split())
SPEC = [(T.NUM, r"\d+(?:\.\d+)?"), (T.STR, r'"(?:\\.|[^"\\])*"'), (T.ID, r"[A-Za-z_]\w*"), (T.OP, r"==|!=|<=|>=|&&|\|\||[-+*/%<>=!(){}\[\],;.]")]
MASTER = re.compile("|".join(f"(?P<{k.name}>{p})" for k, p in SPEC) + r"|(?P<SKIP>[ \t\r]+|#[^\n]*)|(?P<NL>\n)|(?P<BAD>.)")
class LangError(Exception):
    def __init__(self, msg: str, tok: Optional[Token] = None):
        self.tok = tok
        super().__init__(f"{msg} at {tok.line}:{tok.col}" if tok else msg)
class Return(Exception):
    def __init__(self, value: Any): self.value = value
def tokenize(src: str) -> Iterator[Token]:
    line, start = 1, 0
    for m in MASTER.finditer(src):
        kind, text, col = m.lastgroup, m.group(), m.start() - start + 1
        if kind == "NL": line += 1; start = m.end()
        elif kind == "BAD": raise LangError(f"unexpected {text!r}", Token(T.OP, text, line, col))
        elif kind != "SKIP":
            k = T[kind]
            yield Token(T.KW if k is T.ID and text in KEYWORDS else k, text, line, col)
    yield Token(T.END, "", line, len(src) - start + 1)
class Env:
    __slots__ = ("vars", "up")
    def __init__(self, up: Optional[Env] = None, **vars: Any): self.vars, self.up = vars, up
    def find(self, name: str) -> dict[str, Any]:
        env: Optional[Env] = self
        while env is not None:
            if name in env.vars: return env.vars
            env = env.up
        raise LangError(f"undefined variable {name}")
Eval = Callable[[Env], Any]
POWER = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}
OPS: dict[str, Callable[[Any, Any], Any]] = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b, "%": lambda a, b: a % b,
       "==": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b}
def show(v: Any) -> str:
    if v is None: return "nil"
    if isinstance(v, bool): return str(v).lower()
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    if isinstance(v, list): return "[" + ", ".join(map(show, v)) + "]"
    return "<fn>" if callable(v) else str(v)
class Parser:
    def __init__(self, src: str): self.toks = list(tokenize(src)); self.i = 0
    @property
    def cur(self) -> Token: return self.toks[self.i]
    def next(self) -> Token: self.i += 1; return self.toks[self.i - 1]
    def accept(self, *texts: str) -> Optional[Token]:
        return self.next() if self.cur.text in texts and self.cur.kind in (T.OP, T.KW) else None
    def expect(self, text: str) -> Token:
        if tok := self.accept(text): return tok
        raise LangError(f"expected {text!r}, got {self.cur.text or 'end'!r}", self.cur)
    def program(self) -> Eval:
        body = []
        while self.cur.kind is not T.END: body.append(self.stmt())
        return self.seq(body)
    @staticmethod
    def seq(body: list[Eval]) -> Eval:
        def run(env: Env) -> Any:
            r = None
            for s in body: r = s(env)
            return r
        return run
    def block(self) -> Eval:
        self.expect("{"); body = []
        while not self.accept("}"): body.append(self.stmt())
        inner = self.seq(body)
        return lambda env: inner(Env(env))
    def stmt(self) -> Eval:
        if self.accept("let"):
            name = self.next().text; self.expect("="); value = self.expr(); self.expect(";")
            def let(env: Env) -> None: env.vars[name] = value(env)
            return let
        if self.accept("print"):
            args = [self.expr()]
            while self.accept(","): args.append(self.expr())
            self.expect(";")
            return lambda env: print(*(show(a(env)) for a in args))
        if self.accept("if"):
            test, yes = self.expr(), self.block()
            no = (self.block() if self.cur.text == "{" else self.stmt()) if self.accept("else") else None
            return lambda env: yes(env) if test(env) else no(env) if no else None
        if self.accept("while"):
            test, body = self.expr(), self.block()
            def loop(env: Env) -> None:
                while test(env): body(env)
            return loop
        if self.accept("return"):
            value = self.expr(); self.expect(";")
            def ret(env: Env) -> None: raise Return(value(env))
            return ret
        e = self.expr(); self.expect(";")
        return e
    def expr(self, power: int = 0) -> Eval:
        left = self.unary()
        while (tok := self.cur).kind is T.OP and POWER.get(tok.text, 0) > power:
            self.next(); left = self.binary(tok, left, self.expr(POWER[tok.text]))
        if self.cur.text == "=" and power == 0:
            eq = self.next(); value = self.expr(); name = self.last_name if left is self.last_var else None
            if name is None: raise LangError("cannot assign", eq)
            def assign(env: Env) -> Any: env.find(name)[name] = v = value(env); return v
            return assign
        return left
    last_var: Optional[Eval] = None
    last_name = ""
    def binary(self, tok: Token, a: Eval, b: Eval) -> Eval:
        op = tok.text
        if op == "&&": return lambda env: a(env) and b(env)
        if op == "||": return lambda env: a(env) or b(env)
        fn = OPS[op]
        def run(env: Env) -> Any:
            try: return fn(a(env), b(env))
            except TypeError: raise LangError(f"bad operands for {op}", tok) from None
            except ZeroDivisionError: raise LangError("division by zero", tok) from None
        return run
    def unary(self) -> Eval:
        if self.accept("-"): e = self.unary(); return lambda env: -e(env)
        if self.accept("!"): e = self.unary(); return lambda env: not e(env)
        return self.postfix(self.atom())
    def postfix(self, e: Eval) -> Eval:
        while True:
            if self.accept("("):
                args = []
                while not self.accept(")"):
                    args.append(self.expr())
                    if not self.accept(","): self.expect(")"); break
                e = (lambda f, args: lambda env: f(env)(*[a(env) for a in args]))(e, args)
            elif self.accept("["):
                i = self.expr(); self.expect("]")
                e = (lambda x, i: lambda env: x(env)[int(i(env))])(e, i)
            else: return e
    def atom(self) -> Eval:
        tok = self.next()
        if tok.kind is T.NUM: num = float(tok.text); return lambda env: num
        if tok.kind is T.STR: text = tok.text[1:-1].replace("\\n", "\n").replace('\\"', '"'); return lambda env: text
        if tok.kind is T.ID:
            name = tok.text
            def var(env: Env) -> Any: return env.find(name)[name]
            self.last_var, self.last_name = var, name
            return self.last_var
        match tok.text:
            case "true" | "false": value = tok.text == "true"; return lambda env: value
            case "nil": return lambda env: None
            case "(": e = self.expr(); self.expect(")"); return e
            case "[":
                items = []
                while not self.accept("]"):
                    items.append(self.expr())
                    if not self.accept(","): self.expect("]"); break
                return lambda env: [i(env) for i in items]
            case "fn":
                self.expect("("); params = []
                while not self.accept(")"):
                    params.append(self.next().text)
                    if not self.accept(","): self.expect(")"); break
                body = self.block()
                def make(env: Env) -> Any:
                    def call(*args: Any) -> Any:
                        if len(args) != len(params): raise LangError(f"expected {len(params)} arguments, got {len(args)}")
                        try: body(Env(env, **dict(zip(params, args))))
                        except Return as r: return r.value
                        return None
                    return call
                return make
        raise LangError(f"unexpected {tok.text or 'end'!r}", tok)
def run(src: str) -> None:
    env = Env(len=lambda x: float(len(x)), str=show, push=lambda xs, x: xs.append(x))
    try: Parser(src).program()(env)
    except LangError as e: print("error:", e, "|", e.tok or "-")
run('''let fib = fn(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); };
print "fib", fib(15), 7 / 2, 10 % 4, -3 + 2 * (4 - 1);  # comment
let counter = fn() { let n = 0; return fn() { n = n + 1; return n; }; };
let c = counter(); c(); c(); print c(), counter()();
let xs = [1, "two", [3, nil], true]; push(xs, fn(x) { return x; });
print xs, len(xs), xs[2][0], xs[4]("id"), "a" + "b" == "ab", !false && nil, 0 || "or";
let i = 0; while i < 3 { print "i =", i; i = i + 1; }
if i == 4 { print "no"; } else if i == 3 { print "yes\\n!"; } else { print "never"; }''')
for bad in ["let x = 1 / 0;", "print y;", "let = 3;", "print 1 +;", "print @;", "fn(a) { }(1, 2);", "1 = 2;", "print [1, 2", 'print "a" - 1;']: run(bad)
print(*list(tokenize("let x = 1.5;\n  y"))[:4], sep=" ")
