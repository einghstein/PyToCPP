"""Classes based on tuple, `class Token(tuple)`, become ordinary classes that act like a tuple.

It works for a tuple of fixed length that `__new__` makes:

    def __new__(cls, kind, text, pos):              def __init__(self, kind, text, pos):
        obj = tuple.__new__(cls, (kind, text))  =>      self._tuple_0, self._tuple_1 = kind, text
        obj.pos = pos                                   self.pos = pos
        return obj

A class of any other form stays as it is, and is refused later with its own line.
"""
from __future__ import annotations

import ast
import copy
from typing import Optional

_METHODS = '''
class _:
    def _tuple(self):
        return ({items})
    def __len__(self):
        return {count}
    def __iter__(self):
        return iter(list(self._tuple()))
    def __getitem__(self, index):
        return self._tuple()[index]
    def __contains__(self, item):
        return item in self._tuple()
    def __eq__(self, other):
        return self._tuple() == (other._tuple() if isinstance(other, {name}) else other)
    def __hash__(self):
        return hash(self._tuple())
    def __lt__(self, other):
        return self._tuple() < (other._tuple() if isinstance(other, {name}) else other)
    def __le__(self, other):
        return self._tuple() <= (other._tuple() if isinstance(other, {name}) else other)
    def __gt__(self, other):
        return self._tuple() > (other._tuple() if isinstance(other, {name}) else other)
    def __ge__(self, other):
        return self._tuple() >= (other._tuple() if isinstance(other, {name}) else other)
    def __repr__(self):
        return repr(self._tuple())
    def count(self, value):
        return list(self._tuple()).count(value)
'''


def plain_tuple_classes(tree: ast.Module) -> None:
    done: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or len(node.bases) != 1 or node.keywords:
            continue
        base = node.bases[0]
        name = base.value if isinstance(base, ast.Subscript) else base
        name = name.id if isinstance(name, ast.Name) else ""
        if name in ("tuple", "Tuple"):
            if _rewrite(node, None):
                done.add(node.name)
        elif name in done:
            if not any(isinstance(s, ast.FunctionDef) and s.name == "__new__" for s in node.body) \
                    or _rewrite(node, name):
                node.is_tuple_class = True                   # type: ignore[attr-defined]
                done.add(node.name)


def _rewrite(node: ast.ClassDef, parent: Optional[str]) -> bool:
    news = [s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == "__new__"]
    real = [s for s in news if not any(ast.unparse(d).split(".")[-1] == "overload" for d in s.decorator_list)]
    names = {s.name for s in node.body if isinstance(s, ast.FunctionDef)}
    if len(real) != 1 or real[0].decorator_list or "__init__" in names or parent is None and "__getitem__" in names:
        return False
    init = _constructor(copy.deepcopy(real[0]), parent)
    if init is None:
        return False
    func, count = init
    body: list[ast.stmt] = []
    for stmt in node.body:
        if stmt is real[0]:
            body.append(func)
        elif stmt not in news:
            body.append(stmt)
    node.body = body
    node.is_tuple_class = True                               # type: ignore[attr-defined]
    if parent is not None:
        return True
    node.bases = []
    for method in (s for s in body if isinstance(s, ast.FunctionDef) and s.args.args):
        _Items(method.args.args[0].arg, count).visit(method)
    items = "".join(f"self._tuple_{i}, " for i in range(count))
    added = ast.parse(_METHODS.format(items=items, count=count, name=node.name)).body[0]
    for method in added.body:                                # type: ignore[attr-defined]
        if method.name not in names:
            for part in ast.walk(method):
                if hasattr(part, "lineno"):
                    ast.copy_location(part, node)
            body.append(method)
    return True


def _constructor(func: ast.FunctionDef, parent: Optional[str]) -> Optional[tuple[ast.FunctionDef, int]]:
    """__new__ as __init__, and the number of items."""
    if not func.args.args or not isinstance(func.body[-1], ast.Return):
        return None
    cls, last = func.args.args[0].arg, func.body[-1]
    made, count = "", 0
    if isinstance(last.value, ast.Name):
        made = last.value.id
        func.body.pop()
    elif last.value is not None:
        func.body[-1] = ast.copy_location(ast.Assign([ast.Name("self", ast.Store())], last.value), last)
        made = "self"
    if not made or made == cls:
        return None
    calls = 0
    for i, stmt in enumerate(func.body):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == made):
            continue
        call = stmt.value
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "__new__"
                and ast.unparse(call.func.value) in ("super()", parent or "tuple")
                and call.args and isinstance(call.args[0], ast.Name) and call.args[0].id == cls):
            return None
        calls += 1
        if parent is None:
            if len(call.args) != 2 or call.keywords or not isinstance(call.args[1], ast.Tuple) \
                    or not call.args[1].elts or any(isinstance(e, ast.Starred) for e in call.args[1].elts):
                return None
            values = call.args[1].elts
            count = len(values)
            new: ast.stmt = ast.Assign([ast.Tuple([ast.Attribute(ast.Name(made, ast.Load()), f"_tuple_{k}", ast.Store())
                                                   for k in range(count)], ast.Store())], call.args[1])
            if count == 1:
                new = ast.Assign([ast.Attribute(ast.Name(made, ast.Load()), "_tuple_0", ast.Store())], values[0])
        else:
            start = ast.parse("super().__init__()").body[0]
            start.value.args, start.value.keywords = call.args[1:], call.keywords  # type: ignore[attr-defined]
            new = start
        for part in ast.walk(new):
            if isinstance(part, (ast.expr, ast.stmt)):
                ast.copy_location(part, stmt)
        func.body[i] = new
    used = [n.id for s in func.body for n in ast.walk(s) if isinstance(n, ast.Name)]
    returns = any(isinstance(n, ast.Return) for s in func.body for n in ast.walk(s))
    if calls != 1 or cls in used or returns or made != "self" and "self" in used:
        return None
    for stmt in func.body:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Name) and n.id == made:
                n.id = "self"
    func.name, func.returns, func.args.args[0].arg = "__init__", None, "self"
    return func, count


class _Items(ast.NodeTransformer):
    """self[0] of the class itself is the field, whose type is known."""

    def __init__(self, me: str, count: int) -> None:
        self.me, self.count = me, count

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        self.generic_visit(node)
        i = node.slice.value if isinstance(node.slice, ast.Constant) else None
        if isinstance(node.value, ast.Name) and node.value.id == self.me and type(i) is int and 0 <= i < self.count:
            return ast.copy_location(ast.Attribute(node.value, f"_tuple_{i}", node.ctx), node)
        return node
