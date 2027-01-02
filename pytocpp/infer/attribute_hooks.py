"""Classes with __getattr__, __setattr__ or __delattr__.

`x.name`, where the class of x has no such attribute, becomes the call `x.__getattr__("name")` in the syntax tree, and
with __setattr__ the statement `x.name = value` becomes `x.__setattr__("name", value)`.  After that they are calls like
any other.  For an x of unknown type the bridges py_getattr() and py_setattr() do the same (codegen/bridges.py).
"""
from __future__ import annotations

import ast
from typing import Any, Optional

from ..model import ClassInfo
from ..types import ANY, BOOL, BOTTOM, FLOAT, INT, STR, InstT, Type
from .classes import has_hook
from .engine import EngineBase

_LIKE = {"list": list, "dict": dict, "OrderedDict": dict, "defaultdict": dict}


class AttributeHookMixin(EngineBase):
    def hook_call(self, node: Any, recv: ast.expr, hook: str, *values: ast.expr) -> ast.expr:
        """`recv.hook("name", value)`; ``node`` is the attribute."""
        func = ast.copy_location(ast.Attribute(recv, hook, ast.Load()), node)
        name = ast.copy_location(ast.Constant(node.attr), node)
        return ast.copy_location(ast.Call(func, [name, *values], []), node)

    def missing_attribute(self, node: ast.expr, cls: ClassInfo, name: str) -> Optional[Type]:
        """Reads `x.name` through __getattr__, if the class has it."""
        if not isinstance(node, ast.Attribute):
            return None
        if cls.container and hasattr(_LIKE[cls.container], name):
            raise self.fail(f"{cls.container}.{name} is not supported for a class based on {cls.container}", node)
        if not has_hook(cls, "__getattr__"):
            if any(has_hook(s, "__getattr__") for s in cls.all_subclasses()):
                return self.dynamic_attribute(node, InstT(cls), name)   # type: ignore[attr-defined]
            return None
        call = self.hook_call(node, node.value, "__getattr__")
        for key in ("sym", "access", "called"):
            node.__dict__.pop(key, None)
        node.__class__ = ast.Call                             # every mention of this node is the call from now on
        node.func, node.args, node.keywords = call.func, call.args, []    # type: ignore[attr-defined]
        self.solver.changed = True
        return self.expr(node)                                # type: ignore[attr-defined]

    def hooked(self, target: ast.expr, hook: str) -> bool:
        """Does storing to or deleting ``target`` go through the method ``hook``?"""
        if not isinstance(target, ast.Attribute) or getattr(target, "forced", False):
            return False
        t = self.ref(target.value)                            # type: ignore[attr-defined]
        if not isinstance(t, InstT):
            return False
        if not has_hook(t.cls, hook):
            if any(has_hook(s, hook) for s in t.cls.all_subclasses()):
                raise self.fail(f"only some classes derived from '{t.cls.name}' have {hook}, which is not supported",
                                target, f"define it in '{t.cls.name}'")
            return False
        return True

    def store_hooked(self, node: ast.stmt, targets: list[ast.expr], value: Optional[ast.expr]) -> bool:
        """`x.name = value` with __setattr__ becomes a call; True if it did."""
        found = [t for t in targets if self.hooked(t, "__setattr__")]
        if not found:
            return False
        target = found[0]
        place = target.value                                  # type: ignore[attr-defined]
        while isinstance(place, ast.Attribute):
            place = place.value
        if len(targets) > 1 or value is None or not isinstance(place, ast.Name):
            raise self.fail("this form of assignment is not supported for a class with __setattr__", node,
                            "write x.name = value, with a variable x")
        if isinstance(node, ast.AugAssign):
            left = ast.copy_location(ast.Attribute(target.value, target.attr, ast.Load()), target)   # type: ignore
            both = ast.copy_location(ast.BinOp(left, node.op, value), node)
            old, new = self.expr(left), self.expr(value)      # type: ignore[attr-defined]
            if old is BOTTOM or new is BOTTOM:
                return not self.settling
            if old is not ANY and not any(old is p for p in (INT, FLOAT, BOOL, STR)):
                raise self.fail("changing a value in place is not supported for a class with __setattr__", node,
                                "write x.name = x.name + value")
            both.inplace = old is ANY                         # type: ignore[attr-defined]
            value = both
        call = self.hook_call(target, target.value, "__setattr__", value)   # type: ignore[attr-defined]
        node.__class__ = ast.Expr
        node.value = call                                     # type: ignore[attr-defined]
        self.solver.changed = True
        self.expr(call)                                       # type: ignore[attr-defined]
        return True


__all__ = ["AttributeHookMixin"]
