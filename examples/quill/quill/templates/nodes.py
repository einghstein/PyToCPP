"""Expressions and statements of a template; each of them knows how to run itself."""
from __future__ import annotations

import operator
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Iterable

from ..errors import TemplateError, UndefinedError
from .filters import FILTERS, TESTS, Markup, to_text
from .scope import LoopInfo, Scope, Undefined, lookup

if TYPE_CHECKING:
    from .environment import Environment


@dataclass
class Context:
    """What a template sees while it runs."""

    env: Environment
    scope: Scope
    out: list[str]
    blocks: dict[str, list[Block]] = field(default_factory=dict)
    template: str = ""


class Expr(ABC):
    line: int = 0

    @abstractmethod
    def evaluate(self, ctx: Context) -> Any: ...


@dataclass
class Literal(Expr):
    value: Any

    def evaluate(self, ctx: Context) -> Any:
        return self.value


@dataclass
class Name(Expr):
    name: str
    line: int

    def evaluate(self, ctx: Context) -> Any:
        return ctx.scope.get(self.name)


@dataclass
class ListExpr(Expr):
    items: list[Expr]

    def evaluate(self, ctx: Context) -> Any:
        return [item.evaluate(ctx) for item in self.items]


@dataclass
class DictExpr(Expr):
    pairs: list[tuple[Expr, Expr]]

    def evaluate(self, ctx: Context) -> Any:
        return {key.evaluate(ctx): value.evaluate(ctx) for key, value in self.pairs}


@dataclass
class Attribute(Expr):
    target: Expr
    name: str
    line: int

    def evaluate(self, ctx: Context) -> Any:
        target = self.target.evaluate(ctx)
        if isinstance(target, Undefined):
            raise UndefinedError(target.name, path=ctx.template, line=self.line)
        return lookup(target, self.name)


@dataclass
class Item(Expr):
    target: Expr
    index: Expr
    line: int

    def evaluate(self, ctx: Context) -> Any:
        target, index = self.target.evaluate(ctx), self.index.evaluate(ctx)
        try:
            return target[index]
        except (KeyError, IndexError):
            return Undefined(f"[{index!r}]")
        except TypeError as e:
            raise TemplateError(str(e), path=ctx.template, line=self.line) from e


@dataclass
class Slice(Expr):
    target: Expr
    start: Expr | None
    stop: Expr | None

    def evaluate(self, ctx: Context) -> Any:
        start = self.start.evaluate(ctx) if self.start else None
        stop = self.stop.evaluate(ctx) if self.stop else None
        return self.target.evaluate(ctx)[start:stop]


@dataclass
class Call(Expr):
    function: Expr
    args: list[Expr]
    kwargs: dict[str, Expr]
    line: int

    def evaluate(self, ctx: Context) -> Any:
        function = self.function.evaluate(ctx)
        if isinstance(function, Undefined):
            raise UndefinedError(function.name, path=ctx.template, line=self.line)
        if not callable(function):
            raise TemplateError(f"{type(function).__name__} cannot be called", path=ctx.template, line=self.line)
        return function(*[a.evaluate(ctx) for a in self.args],
                        **{name: a.evaluate(ctx) for name, a in self.kwargs.items()})


@dataclass
class Filter(Expr):
    target: Expr
    name: str
    args: list[Expr]
    line: int

    def evaluate(self, ctx: Context) -> Any:
        function = ctx.env.filters.get(self.name) or FILTERS[self.name]
        value = self.target.evaluate(ctx)
        args = [a.evaluate(ctx) for a in self.args]
        try:
            return function(value, *args)
        except (TypeError, ValueError, AttributeError) as e:
            raise TemplateError(f"filter '{self.name}': {e}", path=ctx.template, line=self.line) from e


@dataclass
class Test(Expr):
    target: Expr
    name: str
    negated: bool

    def evaluate(self, ctx: Context) -> Any:
        return TESTS[self.name](self.target.evaluate(ctx)) is not self.negated


_BINARY: dict[str, Callable[[Any, Any], Any]] = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "//": operator.floordiv,
    "%": operator.mod, "**": operator.pow, "==": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
    "in": lambda a, b: a in b, "not in": lambda a, b: a not in b,
}


@dataclass
class Binary(Expr):
    sign: str
    left: Expr
    right: Expr
    line: int

    def evaluate(self, ctx: Context) -> Any:
        left = self.left.evaluate(ctx)
        if self.sign == "and":
            return left and self.right.evaluate(ctx)
        if self.sign == "or":
            return left or self.right.evaluate(ctx)
        right = self.right.evaluate(ctx)
        if self.sign == "~":
            return to_text(left) + to_text(right)
        try:
            return _BINARY[self.sign](left, right)
        except (TypeError, ZeroDivisionError) as e:
            raise TemplateError(str(e), path=ctx.template, line=self.line) from e


@dataclass
class Unary(Expr):
    sign: str
    operand: Expr

    def evaluate(self, ctx: Context) -> Any:
        value = self.operand.evaluate(ctx)
        return not value if self.sign == "not" else -value


@dataclass
class Conditional(Expr):
    test: Expr
    then: Expr
    otherwise: Expr | None

    def evaluate(self, ctx: Context) -> Any:
        if self.test.evaluate(ctx):
            return self.then.evaluate(ctx)
        return self.otherwise.evaluate(ctx) if self.otherwise else ""


# ---- statements


class Statement(ABC):
    @abstractmethod
    def run(self, ctx: Context) -> None: ...


def run_all(body: Iterable[Statement], ctx: Context) -> None:
    for statement in body:
        statement.run(ctx)


@dataclass
class Output(Statement):
    text: str

    def run(self, ctx: Context) -> None:
        ctx.out.append(self.text)


@dataclass
class Print(Statement):
    value: Expr
    line: int

    def run(self, ctx: Context) -> None:
        value = self.value.evaluate(ctx)
        if isinstance(value, Undefined) and ctx.env.strict:
            raise UndefinedError(value.name, path=ctx.template, line=self.line)
        ctx.out.append(value.text if isinstance(value, Markup) else Markup.escape(value).text)


@dataclass
class If(Statement):
    branches: list[tuple[Expr, list[Statement]]]
    otherwise: list[Statement]

    def run(self, ctx: Context) -> None:
        for test, body in self.branches:
            if test.evaluate(ctx):
                run_all(body, ctx)
                return
        run_all(self.otherwise, ctx)


@dataclass
class For(Statement):
    names: list[str]
    source: Expr
    test: Expr | None
    body: list[Statement]
    otherwise: list[Statement]
    line: int

    def run(self, ctx: Context) -> None:
        source = self.source.evaluate(ctx)
        if isinstance(source, Undefined):
            raise UndefinedError(source.name, path=ctx.template, line=self.line)
        try:
            items = list(source.items() if isinstance(source, Mapping) and len(self.names) == 2 else source)
        except TypeError as e:
            raise TemplateError(str(e), path=ctx.template, line=self.line) from e
        with ctx.scope.nested() as scope:
            if self.test is not None:
                kept = []
                for item in items:
                    self._bind(scope, item, ctx)
                    if self.test.evaluate(ctx):
                        kept.append(item)
                items = kept
            loop = LoopInfo(items)
            scope["loop"] = loop
            for item in loop:
                self._bind(scope, item, ctx)
                run_all(self.body, ctx)
        if not items:
            run_all(self.otherwise, ctx)

    def _bind(self, scope: Scope, item: Any, ctx: Context) -> None:
        if len(self.names) == 1:
            scope[self.names[0]] = item
            return
        try:
            for name, part in zip(self.names, item, strict=True):
                scope[name] = part
        except (TypeError, ValueError):
            raise TemplateError(f"cannot unpack {item!r} into {', '.join(self.names)}",
                                path=ctx.template, line=self.line) from None


@dataclass
class Set(Statement):
    name: str
    value: Expr

    def run(self, ctx: Context) -> None:
        ctx.scope[self.name] = self.value.evaluate(ctx)


@dataclass
class Block(Statement):
    name: str
    body: list[Statement]

    def run(self, ctx: Context) -> None:
        self.run_level(ctx, 0)

    def run_level(self, ctx: Context, level: int) -> None:
        """Level 0 is the version of the most derived template; super() goes up."""
        versions = ctx.blocks.get(self.name) or [self]

        def parent() -> Markup:
            if level + 1 >= len(versions):
                raise TemplateError(f"there is no block '{self.name}' above", path=ctx.template)
            saved, ctx.out = ctx.out, []
            try:
                self.run_level(ctx, level + 1)
                return Markup("".join(ctx.out))
            finally:
                ctx.out = saved

        with ctx.scope.nested() as scope:
            scope["super"] = parent
            run_all(versions[level].body, ctx)


@dataclass
class Include(Statement):
    name: Expr
    line: int

    def run(self, ctx: Context) -> None:
        template = ctx.env.get(to_text(self.name.evaluate(ctx)))
        inner = Context(ctx.env, ctx.scope, ctx.out, ctx.blocks, template.name)
        run_all(template.body, inner)


@dataclass
class Macro(Statement):
    name: str
    params: list[tuple[str, Expr | None]]
    body: list[Statement]

    def run(self, ctx: Context) -> None:
        defined_in = ctx.scope

        def call(*args: Any, **kwargs: Any) -> Markup:
            if len(args) > len(self.params):
                raise TemplateError(f"macro '{self.name}' takes {len(self.params)} arguments, not {len(args)}",
                                    path=ctx.template)
            unknown = sorted(kwargs.keys() - {name for name, _ in self.params})
            if unknown:
                raise TemplateError(f"macro '{self.name}' has no parameter '{unknown[0]}'", path=ctx.template)
            scope = Scope(defined_in)
            for i, (name, default) in enumerate(self.params):
                if i < len(args):
                    scope[name] = args[i]
                elif name in kwargs:
                    scope[name] = kwargs[name]
                else:
                    scope[name] = default.evaluate(ctx) if default is not None else Undefined(name)
            inner = Context(ctx.env, scope, [], ctx.blocks, ctx.template)
            run_all(self.body, inner)
            return Markup("".join(inner.out))

        ctx.scope[self.name] = call
