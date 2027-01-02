"""Classes based on list, dict, OrderedDict or defaultdict: `class Stack(list)`.

    class Stack(list): ...      =>      class _Stack_list: (from containers.py)
                                        class Stack(_Stack_list): ...

`_Stack_list` holds the items in `self._contents` and is marked with `node.container = "list"`, which says what
isinstance() answers.  Inference goes to `x._contents` itself wherever the class does not override a method
(ContainerMixin in infer/container_uses.py), so the types and the speed are those of a plain list.

This runs for the whole program at once, because only the methods it mentions are added: each one is code for the
C++ compiler, and one that nothing calls knows no types.
"""
from __future__ import annotations

import ast
import copy
from functools import cache
from pathlib import Path
from typing import Iterable

from .model import ModuleInfo

KINDS = {"list": ("_list",), "dict": ("_dict",), "OrderedDict": ("_dict", "_OrderedDict"),
         "defaultdict": ("_dict", "_defaultdict")}
_TYPING = {"List": "list", "Dict": "dict", "OrderedDict": "OrderedDict", "DefaultDict": "defaultdict"}
_ALWAYS = {"_make", "__init__", "__len__", "__iter__", "__contains__", "__getitem__", "__repr__"}
_OPERATORS = {ast.Add: ("__add__", "__iadd__"), ast.Mult: ("__mul__", "__rmul__", "__imul__"),
              ast.BitOr: ("__or__", "__ior__")}


@cache
def _parts() -> dict[str, ast.ClassDef]:
    path = Path(__file__).with_name("containers.py")
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}


def add_containers(modules: list[ModuleInfo]) -> None:
    found = [(m, body, cls, i, kind) for m in modules for names in [_names(m.tree)]
             for body in bodies(m.tree) for cls in body if isinstance(cls, ast.ClassDef)
             for i, base in enumerate(cls.bases) if (kind := names.get(ast.unparse(_plain(base))))]
    if not found:
        return
    for _, _, cls, i, _ in found:
        _plain_hooks(cls, ast.unparse(_plain(cls.bases[i])))
    trees = [m.tree for m in modules]
    related = family(trees, {cls.name for _, _, cls, _, _ in found})
    mentioned = _mentioned(trees)
    named = _with_keywords(trees, related)
    with_hook = {c.name for t in trees for c in ast.walk(t) if isinstance(c, ast.ClassDef)
                 and any(getattr(s, "name", "") == "__missing__" for s in c.body)}
    for module, body, cls, i, kind in found:
        base = cls.bases[i]
        hooks = bool(with_hook) and bool(with_hook & family(trees, {cls.name}))
        parts = [_parts()[p] for p in KINDS[kind] + (("_missing",) if hooks and kind in ("dict", "OrderedDict") else ())]
        methods = {s.name: s for p in parts for s in p.body if isinstance(s, ast.FunctionDef)}
        made = ast.ClassDef(f"_{cls.name}_{kind}", [], [], [], [], [])
        made.body = [copy.deepcopy(s) for p in parts[:1] for s in p.body if not isinstance(s, ast.FunctionDef)]
        made.body += [copy.deepcopy(s) for name, s in methods.items()
                      if name in _ALWAYS or name in mentioned or name == "__missing__"]
        for func in made.body:
            if isinstance(func, ast.FunctionDef):
                func.direct = any(s is methods[func.name] for s in parts[0].body)      # type: ignore[attr-defined]
                if not named and func.args.kwarg:
                    _without_keywords(func)
                if func.name == "_make" and isinstance(base, ast.Subscript) and kind in ("list", "dict"):
                    first = func.body[0]
                    func.body[0] = ast.AnnAssign(first.targets[0], ast.Subscript(      # type: ignore[attr-defined]
                        ast.Name("list" if kind == "list" else "dict", ast.Load()), base.slice, ast.Load()),
                        first.value, 0)                                                # type: ignore[attr-defined]
        for n in ast.walk(made):
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
                n.forced = True                              # not through a __setattr__ of the class
            if isinstance(n, (ast.If, ast.IfExp)):
                n.const = None                               # type: ignore[attr-defined]
            if isinstance(n, (ast.stmt, ast.expr, ast.arg, ast.keyword)):
                n.lineno, n.col_offset = cls.lineno, cls.col_offset
                n.end_lineno, n.end_col_offset = cls.lineno, cls.col_offset
        made.container = kind                                # type: ignore[attr-defined]
        own = ast.copy_location(ast.Name(made.name, ast.Load()), base)
        _Unbound(ast.unparse(_plain(base)), made.name).visit(cls)
        cls.bases[i] = own
        if kind in ("OrderedDict", "defaultdict"):
            _import(module, kind)
        body.insert(body.index(cls), made)


def _plain(base: ast.expr) -> ast.expr:
    return base.value if isinstance(base, ast.Subscript) else base


def _names(tree: ast.Module) -> dict[str, str]:
    """What this module calls the classes: {'list': 'list', 'collections.OrderedDict': 'OrderedDict'}."""
    bound = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    bound |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    names = {name: name for name in ("list", "dict") if name not in bound}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in ("collections", "typing"):
            for a in node.names:
                real = _TYPING.get(a.name) if node.module == "typing" else a.name
                if real in KINDS:
                    names[a.asname or a.name] = real
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "collections":
                    names.update({f"{a.asname or a.name}.{k}": k for k in ("OrderedDict", "defaultdict")})
                elif a.name == "typing":
                    names.update({f"{a.asname or a.name}.{k}": v for k, v in _TYPING.items()})
    return names


def bodies(tree: ast.Module) -> Iterable[list[ast.stmt]]:
    for node in ast.walk(tree):
        for name in ("body", "orelse", "finalbody"):
            body = getattr(node, name, None)
            if isinstance(body, list) and any(isinstance(s, ast.ClassDef) for s in body):
                yield body


def family(trees: list[ast.Module], names: set[str]) -> set[str]:
    """The classes and those derived from them, by name alone."""
    classes = [n for t in trees for n in ast.walk(t) if isinstance(n, ast.ClassDef)]
    while True:
        more = {c.name for c in classes if any(ast.unparse(_plain(b)).split(".")[-1] in names for b in c.bases)}
        if more <= names:
            return names
        names = names | more


def _mentioned(trees: list[ast.Module]) -> set[str]:
    """Names of methods the program could call, and the operators it uses."""
    out: set[str] = set()
    for tree in trees:
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute):
                out.add(n.attr)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier():
                out.add(n.value)                              # getattr(x, "append")
            elif isinstance(n, ast.Subscript) and not isinstance(n.ctx, ast.Load):
                out.add("__setitem__" if isinstance(n.ctx, ast.Store) else "__delitem__")
            elif isinstance(n, (ast.BinOp, ast.AugAssign)):
                out.update(_OPERATORS.get(type(n.op), ()))
            elif isinstance(n, ast.Name) and n.id == "reversed":
                out.add("__reversed__")
    if out & {"update", "__ior__"}:
        out.add("__setitem__")
    return out


def _with_keywords(trees: list[ast.Module], family: set[str]) -> bool:
    """Is one of the classes ever made or updated with keywords?  If not, the keys need not be strings."""
    names = family | {"__init__", "update", "cls", "__class__", "type"}
    for tree in trees:
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and n.keywords:
                func = n.func.func if isinstance(n.func, ast.Call) else n.func
                if (getattr(func, "attr", None) or getattr(func, "id", None)) in names:
                    return True
    return False


def _without_keywords(func: ast.FunctionDef) -> None:
    func.args.kwarg = None
    func.body = [s for s in func.body if not any(isinstance(n, ast.Name) and n.id == "named" for n in ast.walk(s))]


def _plain_hooks(cls: ast.ClassDef, base: str) -> None:
    """`__getattr__ = dict.get` and `__setattr__ = dict.__setitem__` in the class body, as methods."""
    for i, stmt in enumerate(cls.body):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.Attribute) and ast.unparse(stmt.value.value) == base):
            continue
        name, method = stmt.targets[0].id, stmt.value.attr
        made = {("__getattr__", "get"): "return super().get(name)",
                ("__getattr__", "__getitem__"): "return super().__getitem__(name)",
                ("__setattr__", "__setitem__"): "super().__setitem__(name, value)",
                ("__delattr__", "__delitem__"): "super().__delitem__(name)"}.get((name, method))
        if made is not None:
            value = ", value" if name == "__setattr__" else ""
            func = ast.parse(f"def {name}(self, name{value}):\n    {made}").body[0]
            for n in ast.walk(func):
                if isinstance(n, (ast.stmt, ast.expr, ast.arg)):
                    ast.copy_location(n, stmt)
            cls.body[i] = func


class _Unbound(ast.NodeTransformer):
    """`list.append(self, x)` inside the class is the same as `super().append(x)`."""

    def __init__(self, base: str, made: str) -> None:
        self.base, self.made = base, made

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        func = node.func
        if isinstance(func, ast.Attribute) and node.args and ast.unparse(func.value) == self.base \
                and isinstance(node.args[0], ast.Name) and node.args[0].id == "self":
            func.value = ast.copy_location(ast.Name(self.made, ast.Load()), func.value)
        return node


def _import(module: ModuleInfo, kind: str) -> None:
    """The copied methods use the name `OrderedDict` or `defaultdict`."""
    for node in module.tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "collections" \
                and any(a.name == kind and a.asname is None for a in node.names):
            return
    for node in ast.walk(module.tree):
        if isinstance(node, ast.ImportFrom) and node.module == "collections" and node.level == 0:
            node.names.append(ast.alias(kind))
            return


__all__ = ["KINDS", "add_containers"]
