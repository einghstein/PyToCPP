"""`async`, `await` and `except*`, written with generators before anything else looks at the program.

`async def f` becomes a generator marked ``is_coroutine`` and `await x` a `yield from x` marked ``awaits``, whose
value keeps the type `f` returns (infer/exprs.py).  What is yielded goes to the event loop, library/asyncio.py.
`async with` and `async for` become the statements the language reference gives for them, and an async generator an object
of library/_async_tools.py around a coroutine that yields `Item(x)` for every `yield x`.
"""
from __future__ import annotations

import ast
from typing import Any, Optional

from .errors import TranslateError

ASYNC = (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Await)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
TOOLS = "_async_tools"
GROUPS = "_exception_groups"


class ExceptionClass(ast.expr):
    """`type(e)` of a caught exception, as `__aexit__` gets it."""
    _fields = ("value",)


def uses_async(tree: ast.AST) -> bool:
    return any(isinstance(n, ASYNC) or isinstance(n, ast.FunctionDef) and n.name == "__await__" for n in ast.walk(tree))


def rewrite_async(tree: ast.Module, name: str) -> None:
    groups = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} & {"ExceptionGroup", "BaseExceptionGroup"}
    star = any(isinstance(n, ast.TryStar) for n in ast.walk(tree))
    is_async = uses_async(tree)
    if is_async or star:
        Rewriter().body(tree.body)
    if name == GROUPS:
        return
    if is_async and name != TOOLS:
        add_import(tree, TOOLS, {"AsyncGenerator": "_AsyncGenerator", "Item": "_AsyncItem"})
    wanted: dict[str, Optional[str]] = {g: None for g in sorted(groups)}
    if star:
        wanted["StarHandlers"] = "_StarHandlers"
    if wanted:
        add_import(tree, GROUPS, wanted)


def add_import(tree: ast.Module, module: str, names: Any) -> None:
    at = 0
    while at < len(tree.body) and (isinstance(tree.body[at], ast.Expr) and isinstance(tree.body[at].value, ast.Constant)  # type: ignore
                                   or isinstance(tree.body[at], ast.ImportFrom) and tree.body[at].module == "__future__"):  # type: ignore
        at += 1
    new = ast.ImportFrom(module, [ast.alias(n, shown) for n, shown in names.items()], 0)
    ast.fix_missing_locations(new)
    tree.body.insert(at, new)


def own_nodes(body: list[ast.stmt]) -> Any:
    """Everything in ``body`` except what is inside other functions and classes."""
    stack: list[ast.AST] = list(reversed(body))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, FUNCTIONS):
            stack += reversed(list(ast.iter_child_nodes(node)))


def has_await(node: ast.AST) -> bool:
    """Does this expression need an async function around it?"""
    return any(isinstance(n, ast.Await) or isinstance(n, ast.comprehension) and n.is_async for n in own_nodes([node]))   # type: ignore


class Rewriter(ast.NodeTransformer):
    def __init__(self) -> None:
        self.count = 0
        self.before: list[ast.stmt] = []                      # functions the current statement needs
        self.in_async = self.in_generator = False

    def body(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        saved = self.before
        for stmt in stmts:
            self.before = []
            new = self.visit(stmt)
            out += self.before
            out += new if isinstance(new, list) else [new]
        self.before = saved
        stmts[:] = out
        return stmts

    def generic_visit(self, node: ast.AST) -> ast.AST:
        for field, value in ast.iter_fields(node):
            if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                self.body(value)
            elif isinstance(value, list):
                value[:] = [self.visit(v) if isinstance(v, ast.AST) else v for v in value]
            elif isinstance(value, ast.AST):
                setattr(node, field, self.visit(value))
        return node

    def fresh(self, base: str) -> str:
        self.count += 1
        return f"_{base}_{self.count}"

    def made(self, source: str, at: ast.AST, **parts: Any) -> list[ast.stmt]:
        """Statements from ``source``; a name or statement `NAME` stands for ``parts["NAME"]``."""
        class Fill(ast.NodeTransformer):
            def visit_Name(self, node: ast.Name) -> Any:
                return parts.get(node.id, node)

            def visit_Expr(self, node: ast.Expr) -> Any:
                if isinstance(node.value, ast.Name) and isinstance(parts.get(node.value.id), list):
                    return parts[node.value.id]
                return self.generic_visit(node)

        tree = ast.parse(source)
        for n in ast.walk(tree):
            if hasattr(n, "lineno"):
                ast.copy_location(n, at)
        return Fill().visit(tree).body

    # -- functions -----------------------------------------------------------
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        saved = self.in_async, self.in_generator
        self.in_async = self.in_generator = False
        if node.name == "__await__":                          # `yield from` takes an iterator
            node.name = "__iter__"
        out = self.generic_visit(node)
        self.in_async, self.in_generator = saved
        return out

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        saved = self.in_async, self.in_generator
        makes = any(isinstance(n, ast.Yield) for n in own_nodes(node.body))
        self.in_async, self.in_generator = True, makes
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        self.body(node.body)
        self.in_async, self.in_generator = saved
        fields = {f: getattr(node, f) for f in node._fields if hasattr(node, f)}
        new = ast.copy_location(ast.FunctionDef(**fields), node)
        if not makes:
            new.is_coroutine = True                           # type: ignore[attr-defined]
            return new
        text = [new.body.pop(0)] if ast.get_docstring(node) is not None else []  # type: ignore[arg-type]
        inner, give = self.made("def _items():\n    BODY\nreturn _AsyncGenerator(_items())", node, BODY=new.body)
        inner.is_coroutine = True                             # type: ignore[attr-defined]
        given = {a.arg for a in ast.walk(new.args) if isinstance(a, ast.arg)}
        changed = sorted(given & {n.id for n in own_nodes(inner.body) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)})
        if changed:
            inner.body.insert(0, ast.copy_location(ast.Nonlocal(changed), node))
        new.body, new.returns = [*text, inner, give], None
        return new

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        saved = self.in_async
        self.in_async = False
        out = self.generic_visit(node)
        self.in_async = saved
        return out

    def visit_Yield(self, node: ast.Yield) -> ast.AST:
        self.generic_visit(node)
        if self.in_generator:
            item = ast.Call(ast.Name("_AsyncItem", ast.Load()), [node.value or ast.Constant(None)], [])
            node.value = ast.fix_missing_locations(ast.copy_location(item, node))
        return node

    def visit_Call(self, node: ast.Call) -> ast.AST:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "__await__" and not node.args:
            node.func, node.args = ast.copy_location(ast.Name("iter", ast.Load()), node), [node.func.value]
        elif isinstance(node.func, ast.Name) and node.func.id in ("anext", "aiter") and len(node.args) == 1:
            node.func, node.args = ast.copy_location(ast.Attribute(node.args[0], f"__{node.func.id}__", ast.Load()), node), []
        return self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if node.attr == "TimeoutError" and isinstance(node.value, ast.Name) and node.value.id == "asyncio":
            return ast.copy_location(ast.Name("TimeoutError", ast.Load()), node)     # the same class since 3.11
        return self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST:
        if node.module == "asyncio" and len(node.names) > 1:
            node.names = [a for a in node.names if a.name != "TimeoutError" or a.asname]
        return node

    def visit_Await(self, node: ast.Await) -> ast.AST:
        self.generic_visit(node)
        return self.awaited(node.value, node)

    def awaited(self, value: ast.expr, at: ast.AST) -> ast.expr:
        new = ast.copy_location(ast.YieldFrom(value), at)
        new.awaits = True                                     # type: ignore[attr-defined]
        return new

    def calls(self, text: str, at: ast.AST, **parts: Any) -> ast.expr:
        """`await <text>`"""
        return self.awaited(self.made(text, at, **parts)[0].value, at)   # type: ignore[attr-defined]

    # -- statements ----------------------------------------------------------
    def visit_AsyncWith(self, node: ast.AsyncWith) -> Any:
        if len(node.items) > 1:
            inner = ast.copy_location(ast.AsyncWith(node.items[1:], node.body), node)
            node = ast.copy_location(ast.AsyncWith(node.items[:1], [inner]), node)
        item = node.items[0]
        manager, good, exc = self.fresh("manager"), self.fresh("good"), self.fresh("error")
        source = self.visit(item.context_expr)
        self.body(node.body)
        name = lambda: ast.copy_location(ast.Name(manager, ast.Load()), node)     # noqa: E731
        enter = self.calls("M.__aenter__()", node, M=name())
        caught = ast.copy_location(ExceptionClass(), node)
        caught.value = ast.copy_location(ast.Name(exc, ast.Load()), node)
        first: ast.stmt = ast.Expr(enter) if item.optional_vars is None else ast.Assign([item.optional_vars], enter)
        ast.copy_location(first, node)
        return self.made(f"""{manager} = SOURCE
FIRST
{good} = True
try:
    try:
        BODY
    except BaseException as {exc}:
        {good} = False
        if not LEAVE:
            raise
finally:
    if {good}:
        END""", node, SOURCE=source, FIRST=[first], BODY=node.body,
                         LEAVE=self.calls(f"M.__aexit__(KIND, {exc}, None)", node, M=name(), KIND=caught),
                         END=self.calls("M.__aexit__(None, None, None)", node, M=name()))

    def visit_AsyncFor(self, node: ast.AsyncFor) -> Any:
        items, going = self.fresh("items"), self.fresh("going")
        source = self.visit(node.iter)
        self.body(node.body)
        self.body(node.orelse)
        step = ast.copy_location(ast.Assign([node.target], self.calls(f"{items}.__anext__()", node)), node)
        # `while going` ends without `break` when there is nothing left: then `else` runs.
        return self.made(f"""{items} = SOURCE.__aiter__()
{going} = True
while {going}:
    try:
        STEP
    except StopAsyncIteration:
        {going} = False
    if {going}:
        BODY
else:
    ELSE""" if node.orelse else f"""{items} = SOURCE.__aiter__()
while True:
    try:
        STEP
    except StopAsyncIteration:
        break
    BODY""", node, SOURCE=source, STEP=[step], BODY=node.body, ELSE=node.orelse) + self.made(f"{items} = None", node)

    def visit_TryStar(self, node: ast.TryStar) -> Any:
        error, state, found = self.fresh("error"), self.fresh("handlers"), self.fresh("left")
        self.generic_visit(node)
        handlers: list[ast.stmt] = []
        for handler in node.handlers:
            assert handler.type is not None
            one = handler.name or self.fresh("group")
            handlers += self.made(f"""{one} = {state}.match(lambda e: isinstance(e, TYPE))
if {one} is not None:
    try:
        BODY
    except BaseException as {error}_2:
        {state}.raised.append({error}_2)""", handler, TYPE=handler.type, BODY=handler.body)
        made = self.made(f"""try:
    BODY
except BaseException as {error}:
    {state} = _StarHandlers({error})
    HANDLERS
    {found} = {state}.what_to_raise()
    if {found} is not None:
        raise {found}""", node, BODY=node.body, HANDLERS=handlers)
        made[0].orelse, made[0].finalbody = node.orelse, node.finalbody   # type: ignore[attr-defined]
        return made

    # -- comprehensions ------------------------------------------------------
    def _comprehension(self, node: Any) -> ast.AST:
        if not has_await(node):
            return self.generic_visit(node)
        if not self.in_async:
            raise TranslateError("an async comprehension outside an async function", node)
        if isinstance(node, ast.GeneratorExp):
            raise TranslateError("an async generator expression is not supported: use a list [...] instead", node)
        name = self.fresh("comprehension")
        first = self.visit(node.generators[0].iter)
        node.generators[0].iter = ast.copy_location(ast.Name("_source", ast.Load()), node)
        if isinstance(node, ast.DictComp):
            start, add = "{}", "_made[KEY] = VALUE"
            parts = {"KEY": node.key, "VALUE": node.value}
        else:
            start, add = ("[]", "_made.append(VALUE)") if isinstance(node, ast.ListComp) else ("set()", "_made.add(VALUE)")
            parts = {"VALUE": node.elt}
        body = self.made(add, node, **parts)
        for gen in reversed(node.generators):
            for test in reversed(gen.ifs):
                body = [ast.copy_location(ast.If(test, body, []), node)]
            loop: Any = ast.AsyncFor if gen.is_async else ast.For
            body = [ast.copy_location(loop(gen.target, gen.iter, body, []), node)]
        made = self.made(f"async def {name}(_source):\n    _made = {start}\n    BODY\n    return _made", node, BODY=body)[0]
        self.before.append(self.visit(made))
        return self.calls(f"{name}(FIRST)", node, FIRST=first)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comprehension
