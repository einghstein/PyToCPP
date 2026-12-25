"""Which user functions have no side effects?  Codegen may reorder calls to those."""
from __future__ import annotations

import ast
from typing import Any, Iterator

from ..model import ClassInfo, FuncInfo, Program, StubFunc, VarInfo
from .reach import is_rebound
from ..types import ANY, Con, InstT, TupleT, Type

_PURE_SPECIALS = {"isinstance", "issubclass", "type", "callable", "typing_cast", "hasattr", "auto",
                  "zip_star", "dict"}


_GROWING = {"list", "set", "dict", "deque", "bytearray", "defaultdict", "Counter", "OrderedDict"}


def grows_in_place(node: ast.AST) -> bool:
    """`xs += ys` on a container: every other name of it sees the change."""
    if not isinstance(node, ast.AugAssign):
        return False
    ty = getattr(node.target, "ty", ANY)
    return ty is ANY or isinstance(ty, Con) and ty.cls.name in _GROWING


def mark_pure(program: Program, boxed: bool) -> None:
    """Start from "everything is pure" and remove functions until nothing changes."""
    reasons = {f: _Effects(f, boxed) for f in program.functions}
    pure = {f for f, e in reasons.items() if not e.impure}
    changed = True
    while changed:
        changed = False
        for func in list(pure):
            if any(callee not in pure for callee in reasons[func].callees):
                pure.discard(func)
                changed = True
    for func in program.functions:
        func.pure = func in pure


class _Effects:
    def __init__(self, func: FuncInfo, boxed: bool):
        self.func = func
        self.boxed = boxed
        self.callees: set[FuncInfo] = set()
        self.impure = func.is_generator or func.decorated_as is not None
        body = [func.node.body] if isinstance(func.node, ast.Lambda) else func.node.body
        for node in self._nodes(body):
            if self.impure:
                return
            self._look(node)

    @staticmethod
    def _nodes(body: list[Any]) -> Iterator[ast.AST]:
        from ..loader import child_statements
        todo: list[ast.AST] = list(body)
        while todo:
            node = todo.pop()
            yield node
            if not isinstance(node, (ast.FunctionDef, ast.Lambda, ast.ClassDef)):
                todo.extend(child_statements(node))

    def _call(self, func: FuncInfo) -> None:
        self.callees.add(func)
        if func.cls is not None and func.is_overridden:
            self.callees.update(s.methods[func.name] for s in func.cls.all_subclasses()
                                if func.name in s.methods)

    def _opaque(self, t: Any) -> bool:
        """Could an operation on this value run user code?"""
        if isinstance(t, InstT):
            return True
        if t is ANY:
            return self.boxed
        if isinstance(t, TupleT):
            return any(self._opaque(e.type) for e in t.elems)
        return isinstance(t, Con) and any(self._opaque(a.type) for a in t.args)

    def _look(self, node: ast.AST) -> None:
        if isinstance(node, (ast.Raise, ast.Yield, ast.YieldFrom, ast.With, ast.Delete)):
            self.impure = True
        elif isinstance(node, (ast.Attribute, ast.Subscript)):
            if not isinstance(node.ctx, ast.Load):
                self.impure = True
                return
            if isinstance(node, ast.Subscript):
                self._operator(getattr(node, "op_call", None), [node.value])
                if isinstance(getattr(node.value, "ty", None), Con) \
                        and node.value.ty.cls.name == "defaultdict":   # type: ignore[attr-defined]
                    self.impure = True
                return
            access = getattr(node, "access", None)
            if access == "property":
                self._call(node.sym.getter)                   # type: ignore[attr-defined]
                self.impure |= node.sym.cached                # type: ignore[attr-defined]
            elif access == "dynamic":
                self.impure |= self.boxed
            elif access == "classattr":
                self.impure |= node.sym.assign_count > 1      # type: ignore[attr-defined]
            elif access == "field":
                self.impure |= node.sym.inherits              # type: ignore[attr-defined]
        elif isinstance(node, ast.Name):
            info = getattr(node, "sym", None)
            if isinstance(info, VarInfo) and info.owner is not self.func:
                rebound = is_rebound(info)
                if not isinstance(node.ctx, ast.Load) or rebound:
                    self.impure = True
        elif isinstance(node, (ast.BinOp, ast.AugAssign, ast.UnaryOp)):
            sides = [getattr(node, n, None) for n in ("left", "right", "operand", "target", "value")]
            self._operator(getattr(node, "op_call", None), [s for s in sides if s is not None])
            self.impure |= grows_in_place(node)
        elif isinstance(node, ast.Compare):
            for call in getattr(node, "op_calls", None) or []:
                self._operator(call, [])
            if any(self._opaque(getattr(s, "ty", None)) and not all(
                    isinstance(o, (ast.Is, ast.IsNot)) for o in node.ops)
                   for s in [node.left, *node.comparators]) and None in (node.op_calls or [None]):  # type: ignore
                self.impure = True
        elif isinstance(node, (ast.For, ast.comprehension)):
            self.impure |= self._opaque(getattr(node.iter, "ty", None)) \
                and isinstance(node.iter.ty, InstT)           # type: ignore[attr-defined]
            if isinstance(getattr(node.iter, "ty", None), Con) \
                    and node.iter.ty.cls.name == "Iterator" \
                    and isinstance(node.iter, (ast.Name, ast.Attribute)):   # type: ignore
                self.impure = True                            # consumes the caller's iterator
        elif isinstance(node, ast.FormattedValue):
            self.impure |= self._opaque(getattr(node.value, "ty", None))
        elif isinstance(node, ast.Call):
            self._look_call(node)

    def _operator(self, call: Any, operands: list[ast.expr]) -> None:
        if call is not None:
            self._call(call.func)
        elif any(getattr(o, "ty", None) is ANY for o in operands):
            self.impure |= self.boxed

    def _look_call(self, node: ast.Call) -> None:
        call = getattr(node, "call", None)
        kind = getattr(call, "kind", "dynamic")
        target = getattr(call, "target", None)
        if kind in ("func", "method", "super", "matched") and isinstance(target, FuncInfo):
            self._call(target)
            self.callees.update(call.targets)                 # type: ignore[union-attr]
            self.impure |= target.cache or target.decorated_as is not None
        elif kind == "ctor" and isinstance(target, ClassInfo):
            self._constructor(target)
        elif kind == "enum_ctor":
            pass
        elif kind == "special":
            self.impure |= target not in _PURE_SPECIALS
        elif kind in ("stub_func", "stub_method", "stub_ctor"):
            stub = call.stub or target                        # type: ignore[union-attr]
            pure = isinstance(stub, StubFunc) and (stub.pure or stub.name in ("__init__", "copy",
                                                                             "get", "items", "keys",
                                                                             "values", "sorted"))
            types: list[Type] = [getattr(a, "ty", ANY) for a in node.args]
            self.impure |= not pure or any(self._opaque(t) for t in types)
        else:
            self.impure = True

    def _constructor(self, cls: ClassInfo) -> None:
        for name in ("__init__", "__post_init__"):
            method = cls.find_method(name)
            if method is not None:
                self.callees.add(method)
        # An __init__ stores into the new object only: judged like any function,
        # which makes it impure; good enough.
