"""Classes based on str, `class Name(str)`: objects with attributes that are a str everywhere else.

Their C++ base, py::StrClass, holds the text in `_str_value`.  Here `__new__`, which makes the text, becomes
`__init__`, and calls of str's own methods go to the text:

    def __new__(cls, text, pos):                    def __init__(self, text, pos):
        obj = str.__new__(cls, text)         =>         self._str_value = str(text)
        obj.pos = pos                                   self.pos = pos
        return obj

A `__new__` of any other form stays, and is refused later with its own line.
"""
from __future__ import annotations

import ast
import copy
from typing import Optional

_WRITTEN = {"__str__": "{t}", "__repr__": "repr({t})", "__hash__": "hash({t})", "__len__": "len({t})",
            "__eq__": "{t} == {0}", "__ne__": "{t} != {0}", "__lt__": "{t} < {0}", "__le__": "{t} <= {0}",
            "__gt__": "{t} > {0}", "__ge__": "{t} >= {0}", "__add__": "{t} + {0}", "__mul__": "{t} * {0}",
            "__mod__": "{t} % {0}", "__contains__": "{0} in {t}", "__getitem__": "{t}[{0}]",
            "__iter__": "iter({t})", "__format__": "format({t}, {0})"}


def plain_str_classes(tree: ast.Module) -> None:
    for node in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        first = ast.unparse(node.bases[0]) if node.bases else ""
        others = [ast.unparse(b).split(".")[-1] for b in node.bases[1:]]
        root = first == "str" and not any(o.endswith("Enum") for o in others)
        methods = {s.name: s for s in node.body if isinstance(s, ast.FunctionDef)}
        if root:
            _own_methods(node, methods)
        if "__new__" in methods and not getattr(node, "is_tuple_class", False):
            if [s.name for s in node.body if isinstance(s, ast.FunctionDef)].count("__new__") > 1 \
                    or "__init__" in methods or methods["__new__"].decorator_list or not node.bases:
                continue
            made = _constructor(copy.deepcopy(methods["__new__"]), "str" if root else first)
            if made is None:
                continue
            node.body[node.body.index(methods["__new__"])] = made
        elif root and not _plain_init(node, methods):
            continue
        if root:
            node.is_str_class = True                         # type: ignore[attr-defined]


def _plain_init(node: ast.ClassDef, methods: dict[str, ast.FunctionDef]) -> bool:
    """str's own constructor, before the class's __init__."""
    func = methods.get("__init__")
    if func is None:
        func = ast.parse("def __init__(self, object=''):\n    self._str_value = str(object)").body[0]  # type: ignore
        for part in ast.walk(func):
            if hasattr(part, "lineno"):
                ast.copy_location(part, node)
        node.body.append(func)
        return True
    a = func.args
    if len(a.args) != 2 or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or func.decorator_list:
        return False                                         # str(text, extra) would fail
    me, text = a.args[0].arg, a.args[1].arg
    if any(isinstance(n, ast.Call) and ast.unparse(n.func) in ("super().__init__", "str.__init__")
           for n in ast.walk(func)):
        return False
    func.body.insert(1 if ast.get_docstring(func) is not None else 0, _set_text(me, [ast.Name(text, ast.Load())], func))
    return True


def _set_text(me: str, args: list[ast.expr], at: ast.AST) -> ast.stmt:
    new = ast.parse(f"{me}._str_value = str()").body[0]
    new.value.args = args                                    # type: ignore[attr-defined]
    for part in ast.walk(new):
        if isinstance(part, (ast.expr, ast.stmt)) and not hasattr(part, "lineno"):
            ast.copy_location(part, at)
    for part in (new, new.targets[0], new.targets[0].value, new.value, new.value.func):  # type: ignore[attr-defined]
        ast.copy_location(part, at)
    return new


def _constructor(func: ast.FunctionDef, parent: str) -> Optional[ast.FunctionDef]:
    last = func.body[-1]
    if not func.args.args or not isinstance(last, ast.Return) or last.value is None:
        return None
    cls = func.args.args[0].arg
    if isinstance(last.value, ast.Name):
        made = last.value.id
        func.body.pop()
    else:
        made = "self"
        func.body[-1] = ast.copy_location(ast.Assign([ast.Name("self", ast.Store())], last.value), last)
    names = {n.id for n in ast.walk(func) if isinstance(n, ast.Name)} | {a.arg for a in ast.walk(func.args)
                                                                        if isinstance(a, ast.arg)}
    if made == cls or made != "self" and "self" in names:
        return None
    made_in: list[ast.stmt] = []

    def always(body: list[ast.stmt]) -> bool:
        """Every way through makes the object once."""
        found = False
        for i, stmt in enumerate(body):
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) \
                    and stmt.targets[0].id == made:
                call = stmt.value
                if found or not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                                 and call.func.attr == "__new__" and call.args
                                 and ast.unparse(call.func.value) in ("super()", parent)
                                 and ast.unparse(call.args[0]) == cls):
                    raise _Other
                if parent == "str":
                    if len(call.args) > 3 or call.keywords or any(isinstance(a, ast.Starred) for a in call.args):
                        raise _Other
                    new = _set_text("self", call.args[1:], stmt)
                else:
                    new = ast.parse("super().__init__()").body[0]
                    new.value.args, new.value.keywords = call.args[1:], call.keywords    # type: ignore[attr-defined]
                    for part in ast.walk(new):
                        if hasattr(part, "lineno") and part not in call.args[1:]:
                            ast.copy_location(part, stmt)
                body[i] = new
                made_in.append(new)
                found = True
            elif isinstance(stmt, ast.If) and any(isinstance(n, ast.Name) and n.id == made
                                                  and isinstance(n.ctx, ast.Store) for n in ast.walk(stmt)):
                if found or not (always(stmt.body) and always(stmt.orelse)):
                    raise _Other
                found = True
        return found

    try:
        if not always(func.body):
            return None
    except _Other:
        return None
    for n in ast.walk(func):
        if isinstance(n, (ast.Return, ast.Yield, ast.FunctionDef, ast.Lambda)) and n is not func \
                or isinstance(n, ast.Name) and n.id == made and isinstance(n.ctx, ast.Store):
            return None
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == cls:
            n.value.id = "self"                              # cls.PATTERN
    for n in ast.walk(func):
        if isinstance(n, ast.Name):
            if n.id == cls:
                return None
            if n.id == made:
                n.id = "self"
    func.name, func.returns, func.args.args[0].arg = "__init__", None, "self"
    func.args.args[0].annotation = None
    return func


class _Other(Exception):
    pass


def _own_methods(node: ast.ClassDef, methods: dict[str, ast.FunctionDef]) -> None:
    """super().upper() and str.upper(self) in the class that is based on str."""
    for func in methods.values():
        if func.name != "__new__" and func.args.args:
            _ToText(node.name, func.args.args[0].arg, len(node.bases) == 1).visit(func)


class _ToText(ast.NodeTransformer):
    def __init__(self, cls: str, me: str, only: bool) -> None:
        self.me, self.only = me, only
        self.parents = ("super()", f"super({cls}, {me})")

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        func = node.func
        if not isinstance(func, ast.Attribute) or node.keywords and func.attr in _WRITTEN:
            return node
        args, owner = node.args, ast.unparse(func.value)
        if owner == "str" and args and ast.unparse(args[0]) == self.me:
            args = args[1:]
        elif owner not in self.parents or not hasattr(str, func.attr) or func.attr == "__init__" \
                or not self.only and hasattr(object, func.attr) and func.attr not in _WRITTEN:
            return node
        text = f"{self.me}._str_value"
        if func.attr in _WRITTEN:
            new = ast.parse(_WRITTEN[func.attr].format("_other", t=text), mode="eval").body
            if (len(args) == 1) != ("{0}" in _WRITTEN[func.attr]):
                return node
            new = _Put(args).visit(new)
        elif func.attr.startswith("__"):
            return node
        else:
            new = ast.parse(f"{text}.{func.attr}()", mode="eval").body
            new.args, new.keywords = args, node.keywords     # type: ignore[attr-defined]
        for part in ast.walk(new):
            if isinstance(part, ast.expr) and part not in args:
                ast.copy_location(part, node)
        return new


class _Put(ast.NodeTransformer):
    def __init__(self, args: list[ast.expr]) -> None:
        self.args = args

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return self.args[0] if node.id == "_other" else node
