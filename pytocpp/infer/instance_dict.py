"""vars(x) and x.__dict__: the attributes of an object as a dictionary.

A C++ object has no such dictionary, so one is made whenever the program asks for it.  In
Python it is the object's own: writing to it changes the object, and it shows later changes.
A new one can take its place only where it is read and forgotten at once, as in
`print(vars(x))`, `x.__dict__ == y.__dict__` or `for k, v in vars(x).items()`.  Every other
use is refused; `dict(vars(x))` says that a copy is what you want.

This pass turns `x.__dict__` into `vars(x)` and marks the calls:

  Call .used_up: True when the dictionary is read and forgotten at once
       .live: the loop around it has to see changes made while it runs
       .attribute: it was written `.__dict__`
       .reader: the call it is an argument of, which must not be one of the program's own
"""
from __future__ import annotations

import ast
from typing import Optional

_READERS = {"print", "str", "repr", "len", "dict", "list", "tuple", "sorted", "set", "frozenset", "bool",
            "sum", "min", "max", "any", "all", "format"}
_READER_METHODS = {"dumps", "dump", "copy", "deepcopy", "update", "join", "extend", "format", "write", "pprint",
                   "pformat"}
_VIEWS = {"items", "keys", "values"}


def rewrite_instance_dicts(tree: ast.Module) -> None:
    if any(isinstance(n, ast.Attribute) and n.attr == "__dict__"
           or isinstance(n, ast.Name) and n.id == "vars" for n in ast.walk(tree)):
        _Rewriter().visit(tree)
        _mark(tree)


class _Rewriter(ast.NodeTransformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        if node.attr != "__dict__" or not isinstance(node.ctx, ast.Load):
            return node
        call = ast.copy_location(ast.Call(ast.copy_location(ast.Name("vars", ast.Load()), node),
                                          [node.value], []), node)
        call.attribute = True                                 # type: ignore[attr-defined]
        return call

    def visit_keyword(self, node: ast.keyword) -> ast.AST:
        """json.dumps(x, default=vars)"""
        if node.arg == "default" and isinstance(node.value, ast.Name) and node.value.id == "vars":
            node.value = ast.copy_location(ast.parse("lambda obj: vars(obj)", mode="eval").body, node.value)
            for n in ast.walk(node.value):
                if hasattr(n, "lineno"):
                    ast.copy_location(n, node.value)
        self.generic_visit(node)
        return node


def _mark(tree: ast.Module) -> None:
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "vars":
            node.live = False                                 # type: ignore[attr-defined]
            node.reader = None                                # type: ignore[attr-defined]
            node.used_up = _used_up(node, node, parents)      # type: ignore[attr-defined]


def _used_up(node: ast.AST, call: ast.Call, parents: dict[ast.AST, ast.AST]) -> bool:
    above = parents[node]
    if isinstance(above, (ast.For, ast.comprehension)):
        call.live = above.iter is node                        # type: ignore[attr-defined]
        return above.iter is node
    if isinstance(above, ast.Subscript):
        return above.value is node and isinstance(above.ctx, ast.Load)
    if isinstance(above, ast.Compare):
        return not any(isinstance(op, (ast.Is, ast.IsNot)) for op in above.ops)
    if isinstance(above, ast.BinOp):
        return isinstance(above.op, (ast.BitOr, ast.Mod))
    if isinstance(above, ast.Dict):                           # {**vars(x)}
        return any(k is None and v is node for k, v in zip(above.keys, above.values))
    if isinstance(above, ast.keyword):                        # f(**vars(x))
        return above.arg is None
    if isinstance(above, (ast.If, ast.While, ast.IfExp)):
        return above.test is node
    if isinstance(above, ast.UnaryOp):
        return isinstance(above.op, ast.Not)
    if isinstance(above, (ast.FormattedValue, ast.Expr)):
        return True
    if isinstance(above, ast.Starred):
        return isinstance(parents[above], (ast.List, ast.Tuple, ast.Set, ast.Call))
    if isinstance(above, ast.Lambda):                         # json.dumps(x, default=lambda o: vars(o))
        keyword = parents[above]
        user = parents[keyword]
        call.reader = user                                    # type: ignore[attr-defined]
        return isinstance(keyword, ast.keyword) and keyword.arg == "default" and isinstance(user, ast.Call) \
            and _last_name(user.func) in ("dumps", "dump")
    if isinstance(above, ast.Attribute):
        outer = parents[above]
        if not (isinstance(outer, ast.Call) and outer.func is above) or not isinstance(above.ctx, ast.Load):
            return False
        return above.attr in ("get", "copy") or above.attr in _VIEWS and _used_up(outer, call, parents)
    if isinstance(above, ast.Call):
        call.reader = above                                   # type: ignore[attr-defined]
        return node is not above.func and (above.func.id in _READERS if isinstance(above.func, ast.Name)
                                           else _last_name(above.func) in _READER_METHODS)
    return False


def _last_name(node: ast.expr) -> Optional[str]:
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
