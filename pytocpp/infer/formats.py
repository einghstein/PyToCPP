"""What struct.unpack() returns, read off a format the program spells out.

``struct.unpack("<IH4s", data)`` is a tuple of two ints and bytes.  The format may be a
constant, a name or attribute that only ever holds constants, or put together from them;
f"<{count}I" has an unknown number of ints.  Every other format gives a tuple of Any.
The runtime checks the number and types again, so a mistake here cannot go unnoticed.
"""
from __future__ import annotations

import ast
from typing import Any, NamedTuple, Optional

from ..model import VarInfo
from ..types import ANY, BOOL, BOTTOM, FLOAT, INT, Con, TupleT, Type, Var, type_of
from .engine import EngineBase

COUNT = "\0"                      # stands for a number only the running program knows
_LONGEST = 24                     # longer tuples are py::VTuple
_MOST = 16                        # possible formats looked at
_KINDS = {**dict.fromkeys("bBhHiIlLqQnNP", INT), **dict.fromkeys("efd", FLOAT), "?": BOOL,
          **dict.fromkeys("csp", "bytes")}


def format_values(text: str) -> Optional[tuple[list[Any], bool]]:
    """The kinds of values of a struct format, and whether their number is known."""
    kinds: list[Any] = []
    exact, count = True, ""
    for c in text[1:] if text[:1] in tuple("@=<>!") else text:
        if c in "0123456789" + COUNT:
            count += c
            continue
        if c.isspace() and not count:
            continue
        if c == "x":
            count = ""
            continue
        if c not in _KINDS:
            return None
        if c in "sp" or not count:
            kinds.append(_KINDS[c])
        elif COUNT in count:
            kinds.append(_KINDS[c])
            exact = False
        else:
            kinds += [_KINDS[c]] * min(int(count), _LONGEST + 1)
        count = ""
    return (kinds, exact) if not count else None


class Constants:
    """The texts that names and attributes of a program can hold."""

    def __init__(self, trees: list[ast.Module]) -> None:
        self.names: dict[Any, list[Optional[ast.expr]]] = {}        # by VarInfo
        self.attributes: dict[str, list[Optional[ast.expr]]] = {}   # by name
        for tree in trees:
            plain: dict[int, ast.expr] = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    plain.update((id(t), node.value) for t in node.targets)
                elif isinstance(node, ast.AnnAssign) and node.value is not None:
                    plain[id(node.target)] = node.value
                elif isinstance(node, ast.AnnAssign):
                    plain[id(node.target)] = node.target            # only a declaration
            for node in ast.walk(tree):
                if not isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
                    continue
                value = plain.get(id(node))
                if value is node:
                    continue
                if isinstance(node, ast.Name):
                    self.names.setdefault(getattr(node, "sym", None), []).append(value)
                    self.attributes.setdefault(node.id, []).append(value)
                elif isinstance(node, ast.Attribute):
                    self.attributes.setdefault(node.attr, []).append(value)


class Shape(NamedTuple):
    """What is known about a text: how it starts and ends, or all of it."""
    start: str
    end: str
    whole: bool = False

    def fits(self, name: str) -> bool:
        if self.whole:
            return name == self.start
        return len(name) >= len(self.start) + len(self.end) \
            and name.startswith(self.start) and name.endswith(self.end)


_UNKNOWN = [Shape("", "")]


class FormatMixin(EngineBase):

    def shapes(self, node: ast.expr, depth: int = 0) -> list[Shape]:
        """The texts an expression can be, as in getattr(self, f"visit_{kind}")."""
        if depth > 6:
            return _UNKNOWN
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [Shape(node.value, node.value, True)]
        if isinstance(node, ast.IfExp):
            return self.shapes(node.body, depth + 1) + self.shapes(node.orelse, depth + 1)
        if isinstance(node, ast.JoinedStr) and node.values:
            return self._ends(node.values[0], node.values[-1], len(node.values) == 1, depth)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self._ends(node.left, node.right, False, depth)
        template, sign = None, "%"                            # "do_%s" % x, "do_{}".format(x)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            template = node.left
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "format":
            template, sign = node.func.value, "{"
        if isinstance(template, ast.Constant) and isinstance(template.value, str):
            return [Shape(template.value.partition(sign)[0], "")]
        if isinstance(node, ast.Name):
            info = getattr(node, "sym", None)
            found = self._constants()
            stores = found.names.get(info) or []
            if isinstance(info, VarInfo) and info.kind in ("local", "global") \
                    and len(stores) == info.assign_count and None not in stores \
                    and (info.kind == "local" or len(found.attributes[node.id]) == len(stores)):
                return [s for value in stores for s in self.shapes(value, depth + 1)] if stores else _UNKNOWN
        if isinstance(node, ast.Attribute) and node.attr == "name":
            of = type_of(getattr(node.value, "ty", None) or BOTTOM)
            if of is BOTTOM and not self.settling:
                return []                                     # a later pass knows more
            if isinstance(of, Con) and of.cls.cpp == "py::dataclasses::Field":
                return [Shape(name, name, True) for name in
                        dict.fromkeys(p.name for c in self.program.classes for p in c.dataclass_fields if c.is_dataclass)]
        return _UNKNOWN

    def _ends(self, first: ast.expr, last: ast.expr, whole: bool, depth: int) -> list[Shape]:
        starts, ends = self.shapes(first, depth + 1), self.shapes(last, depth + 1)
        if whole:
            return starts
        return [Shape(a.start, b.end) for a in starts for b in ends][:_MOST] \
            if len(starts) * len(ends) <= _MOST else _UNKNOWN

    def _constants(self) -> Constants:
        found: Optional[Constants] = getattr(self.program, "constants", None)
        if found is None:
            found = Constants([m.tree for m in self.program.modules])
            self.program.constants = found                    # type: ignore[attr-defined]
        return found

    def texts(self, node: ast.expr, depth: int = 0) -> Optional[list[str]]:
        """Every text an expression can be; None when there may be others."""
        if depth > 8:
            return None
        if isinstance(node, ast.Constant):
            return [node.value] if isinstance(node.value, str) else None
        if isinstance(node, ast.IfExp):
            return self._joined(node.body, node.orelse, depth=depth)
        if isinstance(node, ast.BinOp):
            return self._texts_of_operation(node, depth)
        if isinstance(node, ast.JoinedStr):
            out = [""]
            for part in node.values:
                more = self.texts(part, depth + 1) if isinstance(part, ast.Constant) \
                    else self._texts_of_field(part, depth)
                if more is None or len(out) * len(more) > _MOST:
                    return None
                out = [a + b for a in out for b in more]
            return out
        if isinstance(node, (ast.Name, ast.Attribute)):
            found = self._constants()
            values = found.attributes.get(node.attr) if isinstance(node, ast.Attribute) \
                else found.names.get(getattr(node, "sym", None))
            return self._joined(*values, depth=depth) if values else None
        return None

    def _joined(self, *nodes: Optional[ast.expr], depth: int) -> Optional[list[str]]:
        out: list[str] = []
        for node in nodes:
            more = self.texts(node, depth + 1) if node is not None else None
            if more is None:
                return None
            out += [m for m in more if m not in out]
        return out if len(out) <= _MOST else None

    def _texts_of_field(self, part: ast.expr, depth: int) -> Optional[list[str]]:
        if not isinstance(part, ast.FormattedValue) or part.conversion != -1 or part.format_spec:
            return None
        if getattr(part.value, "ty", None) is INT:
            return [COUNT]
        return self.texts(part.value, depth + 1)

    def _texts_of_operation(self, node: ast.BinOp, depth: int) -> Optional[list[str]]:
        left = self.texts(node.left, depth + 1)
        if left is None:
            return None
        if isinstance(node.op, ast.Add):
            right = self.texts(node.right, depth + 1)
            if right is None or len(left) * len(right) > _MOST:
                return None
            return [a + b for a in left for b in right]
        number = getattr(node.right, "ty", None) is INT
        if isinstance(node.op, ast.Mod) and number:
            return [t.replace("%d", COUNT).replace("%i", COUNT) for t in left]
        if isinstance(node.op, ast.Mult) and number and all(len(t) == 1 for t in left):
            return [COUNT + t for t in left]
        return None

    def unpacked(self, node: ast.Call) -> Type:
        """The type of the tuples that the format in a call stands for."""
        given = node.args[:1] or [k.value for k in node.keywords if k.arg == "format"]
        texts = self.texts(given[0]) if given else None
        shapes = [format_values(t) for t in texts or ()]
        if not shapes or None in shapes:
            return self._items(node, ANY)
        kinds, exact = shapes[0]                              # type: ignore[misc]
        if exact and len(kinds) <= _LONGEST and all(s == shapes[0] for s in shapes):
            return self.memo(node, ("struct", tuple(map(str, kinds))),
                             lambda: TupleT(tuple(self._slot_for(k) for k in kinds)))
        every = {k for s in shapes for k in s[0]}             # type: ignore[index]
        return self._items(node, every.pop() if len(every) == 1 else ANY)

    def _items(self, node: ast.Call, kind: Any) -> Type:
        return self.memo(node, ("struct items", str(kind)),
                         lambda: Con(self.tuple_cls, (self._slot_for(kind),)))

    def _slot_for(self, kind: Any) -> Var:
        slot = Var()
        self.flow(Con(self.registry.builtins.classes["bytes"]) if kind == "bytes" else kind, slot)
        return slot


def unpacks(name: str, module: str) -> bool:
    return module == "struct" and name in ("unpack", "unpack_from", "iter_unpack", "Struct")
