"""The abstract classes of collections.abc: as base classes, and in isinstance()."""
from __future__ import annotations

import ast
import copy
from functools import cache
from pathlib import Path
from typing import Iterator

_MODULES = {"typing", "typing_extensions", "collections.abc"}
# Those that only ask for methods, and those that also give some (see mixins.py).
ASKS = {"Iterable": ("__iter__",), "Sized": ("__len__",), "Container": ("__contains__",), "Hashable": ("__hash__",),
        "Collection": ("__iter__", "__len__", "__contains__"), "Reversible": ("__iter__", "__reversed__"),
        "Callable": ("__call__",)}
GIVES = ("Iterator", "Sequence", "MutableSequence", "Mapping", "MutableMapping")
_PARENTS = {"MutableSequence": "Sequence", "MutableMapping": "Mapping"}

_COLLECTION = "Iterable Sized Container Collection "
_SEQUENCE = _COLLECTION + "Reversible Sequence "
_MAPPING = _COLLECTION + "Mapping "
# What the types of the runtime library are.  runtime/pyrt/any_impl.hpp has the same table.
BUILTIN = {
    "str": _SEQUENCE + "Hashable", "tuple": _SEQUENCE + "Hashable", "range": _SEQUENCE + "Hashable",
    "bytes": _SEQUENCE + "Hashable", "bytearray": _SEQUENCE + "MutableSequence", "list": _SEQUENCE + "MutableSequence",
    "deque": _SEQUENCE + "MutableSequence", "ChainMap": _MAPPING + "MutableMapping",
    **{name: _MAPPING + "Reversible MutableMapping" for name in ("dict", "defaultdict", "OrderedDict", "Counter")},
    "set": _COLLECTION + "Set MutableSet", "frozenset": _COLLECTION + "Set Hashable",
}
TESTS = {*ASKS, "Iterator", "Sequence", "MutableSequence", "Mapping", "MutableMapping", "Set", "MutableSet"} - {"Callable"}


@cache
def _mixins() -> dict[str, ast.ClassDef]:
    path = Path(__file__).with_name("mixins.py")
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}


def _imported(tree: ast.Module) -> dict[str, str]:
    """How this module calls the abstract classes: {'Seq': 'Sequence', 'abc.Mapping': 'Mapping'}."""
    known = {*ASKS, *GIVES}
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            for a in node.names:
                if node.module in _MODULES and a.name in known:
                    found[a.asname or a.name] = a.name
                elif f"{node.module}.{a.name}" in _MODULES:
                    found.update({f"{a.asname or a.name}.{name}": name for name in known})
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name in _MODULES:
                    found.update({f"{a.asname or a.name}.{name}": name for name in known})
    return found


def _bodies(tree: ast.Module) -> Iterator[list[ast.stmt]]:
    for node in ast.walk(tree):
        for name in ("body", "orelse", "finalbody"):
            body = getattr(node, name, None)
            if isinstance(body, list) and any(isinstance(s, ast.ClassDef) for s in body):
                yield body


def add_mixins(tree: ast.Module) -> None:
    """Replaces the abstract base classes in a module.  Those that give methods become an ordinary
    class of their own in front of the class: class C_Sequence, class C(C_Sequence)."""
    names = _imported(tree)
    if not names:
        return
    used = False
    for body in list(_bodies(tree)):
        for cls in [s for s in body if isinstance(s, ast.ClassDef)]:
            made: list[ast.ClassDef] = []
            bases: list[ast.expr] = []
            asked: list[tuple[str, str]] = []
            for base in cls.bases:
                target = base.value if isinstance(base, ast.Subscript) else base
                name = names.get(ast.unparse(target), "")
                if name in ASKS:
                    asked += [(name, method) for method in ASKS[name]]
                elif name:
                    made += _own_copy(cls, name)
                    bases.append(ast.copy_location(ast.Name(made[-1].name, ast.Load()), base))
                else:
                    bases.append(base)
            if len(bases) != len(cls.bases) or made:
                cls.bases = bases
                cls.asked = asked                             # type: ignore[attr-defined]
                at = body.index(cls)
                body[at:at] = made
                used |= bool(made)
    if used:
        at = next((i for i, s in enumerate(tree.body) if not (
            isinstance(s, ast.ImportFrom) and s.module == "__future__"
            or isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))), len(tree.body))
        extra = ast.parse("from abc import abstractmethod as _abstractmethod\n"
                          "from collections.abc import Mapping as _Mapping").body
        tree.body[at:at] = [_placed(s, tree.body[min(at, len(tree.body) - 1)]) for s in extra]


def _placed(node: ast.stmt, where: ast.AST) -> ast.stmt:
    for n in ast.walk(node):
        if "lineno" in getattr(n, "_attributes", ()):
            ast.copy_location(n, where)
    return node


def _own_copy(cls: ast.ClassDef, name: str) -> list[ast.ClassDef]:
    mixins = _mixins()
    parts = ([mixins[_PARENTS[name]]] if name in _PARENTS else []) + [mixins[name]]
    views = [mixins[v] for v in ("_KeysView", "_ItemsView", "_ValuesView")] if "Mapping" in name else []
    shown = {v.name: f"_{cls.name}{v.name}" for v in views}
    out = []
    for source in views + [parts[-1]]:
        node = copy.deepcopy(source)
        if source is parts[-1]:
            node.name = f"_{cls.name}_{name}"
            node.bases = []
            node.body = [copy.deepcopy(s) for part in parts for s in part.body]
            node.abc = name                                   # type: ignore[attr-defined]
        else:
            node.name = shown[source.name]
        for n in ast.walk(node):
            if isinstance(n, ast.Name):
                n.id = shown.get(n.id, n.id)
        out.append(_placed(node, cls))
    return out                                                # type: ignore[return-value]


def class_abcs(cls) -> set[str]:
    """The abstract classes that objects of a program class belong to."""
    def has(name: str) -> bool:
        return cls.lookup(name) is not None
    out = {"Hashable"} if hashable(cls) else set()
    out |= {name for name, methods in ASKS.items() if name != "Hashable" and all(map(has, methods))}
    if has("__iter__") and has("__next__"):
        out.add("Iterator")
    for base in cls.mro:
        if base.is_stub:
            out |= set(BUILTIN.get(base.name, "").split())
        elif (name := getattr(base.node, "abc", None)) is not None:
            out |= {name, _PARENTS.get(name, name)}
    if cls.container:
        out |= set(BUILTIN[cls.container].split())
    if cls.is_namedtuple:
        out |= set(BUILTIN["tuple"].split())
    return out


def hashable(cls) -> bool:
    """Has type(x).__hash__ a value?  A class with __eq__ alone sets it to None."""
    for c in cls.mro:
        if c.is_stub:
            continue
        opts = c.dataclass_opts if c.is_dataclass else {}
        if "__hash__" in c.methods or opts.get("unsafe_hash"):
            return True
        if opts.get("eq"):
            return bool(opts.get("frozen"))
        if "__eq__" in c.methods:
            return False
    return True
