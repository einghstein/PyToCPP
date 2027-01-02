"""Classes based on list or dict (container_classes.py): where `x` can stand for `x._contents`."""
from __future__ import annotations

import ast
from typing import Any, Optional

from ..types import BOTTOM, INT, NONE, InstT, Type, children
from .engine import EngineBase
from .patterns import PClass, PIterable, PMapping, PUnion, Pattern

COMPARISONS = ("__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__")


class ContainerMixin(EngineBase):
    def contents(self, node: ast.expr, t: Type, *methods: str) -> ast.expr:
        """`node._contents` if ``t`` is based on a list or dict and has those methods from there, else ``node``."""
        if not isinstance(t, InstT) or t.cls.container is None or not all(self.inherited(t.cls, m) for m in methods):
            return node
        return ast.copy_location(ast.Attribute(node, "_contents", ast.Load()), node)

    @staticmethod
    def inherited(cls: Any, name: str) -> bool:
        """Does ``name`` mean the method of list or dict for every object of the class?"""
        if any(name in s.methods or name in s.properties for s in cls.all_subclasses()):
            return False
        home = next((c for c in cls.mro if not c.is_stub and name in (*c.methods, *c.properties)), None)
        if home is None:
            return name in COMPARISONS
        return getattr(home.node, "container", None) is not None and getattr(home.methods[name].node, "direct", False)

    def matched_contents(self, p: Any, t: Type, kind: str, *methods: str) -> Type:
        """What a sequence or mapping pattern looks at; ``p.contents`` is the type of the field it reads."""
        if not isinstance(t, InstT) or t.cls.container is None or (t.cls.container == "list") != (kind == "list"):
            return t
        for c in {*t.cls.mro, *t.cls.all_subclasses()}:
            for name in methods:
                if name in c.methods and not getattr(c.methods[name].node, "direct", False) \
                        and getattr(c.node, "container", None) is None:
                    raise self.fail(f"this pattern on a '{t.cls.name}', whose class defines {name}, is not supported", p)
        home = next(c for c in t.cls.mro if "_contents" in c.fields)
        p.contents = home.fields["_contents"].var.type
        return p.contents

    def super_contents(self, node: ast.Attribute) -> bool:
        """`super().append(x)` is `self._contents.append(x)`; True if it became that."""
        method = self.current_method()
        cls = method.cls if method is not None else None
        if cls is None or cls.container is None or cls.virtual_bases or method.kind != "method" \
                or node.attr.startswith("__"):
            return False
        found = self.next_in_mro(cls, cls, node.attr)         # type: ignore[attr-defined]
        if not getattr(getattr(found, "node", None), "direct", False):
            return False
        me = ast.copy_location(ast.Name(method.self_name, ast.Load()), node)
        me.is_self, me.method, me.sym = True, method, None    # type: ignore[attr-defined]
        node.value = ast.copy_location(ast.Attribute(me, "_contents", ast.Load()), node)
        return True

    def wants_contents(self, p: Pattern, t: Type) -> bool:
        """A parameter of the runtime that is a list or a dict gets the contents of such an object."""
        if isinstance(p, PUnion):
            return not any(isinstance(m, PIterable) for m in p.members) \
                and any(self.wants_contents(m, t) for m in p.members)
        if not isinstance(t, InstT) or t.cls.container is None:
            return False
        is_list = t.cls.container == "list"
        if isinstance(p, PMapping):
            return not is_list and self.inherited(t.cls, "__iter__")
        return isinstance(p, PClass) and p.cls is (self.list_cls if is_list else self.dict_cls)

    def holds_container(self, t: Type, seen: set) -> bool:
        """Is there an object of such a class in this list, dict or tuple?"""
        if t in seen:
            return False
        seen.add(t)
        return isinstance(t, InstT) and t.cls.container is not None \
            or any(self.holds_container(c.type, seen) for c in children(t))

    def link_unused(self) -> None:
        """A copied method that nothing calls says nothing about the types of the items.  Most of them can go."""
        for cls in self.program.classes:
            info = cls.fields.get("_contents")
            if info is not None and "_make" in cls.methods:   # it only says what the field holds
                self.program.functions.remove(cls.methods["_make"])
                cls.node.body.remove(cls.methods.pop("_make").node)
            args = getattr(info.var.type, "args", ()) if info is not None else ()
            if not args:
                continue
            for name, func in list(cls.methods.items()):
                given = [p.info.var.type for p in func.params if p.kind == "pos"]
                if given and all(t is BOTTOM or t is NONE for t in given) and getattr(func.node, "direct", False) \
                        and not name.startswith("__") and not any(name in s.methods for s in cls.all_subclasses()) \
                        and not cls.virtual_bases and func.overrides is None:
                    del cls.methods[name]                     # nothing calls it
                    self.program.functions.remove(func)
                    cls.node.body.remove(func.node)
            slots = {"item": args[0], "key": args[0], "value": args[-1], "items": info.var}    # type: ignore
            for func in cls.methods.values():
                for p in func.params:
                    if p.info.var.type is not BOTTOM:
                        if p.kind in ("vararg", "kwarg"):
                            inner = p.info.var.type.args[-1]  # type: ignore[attr-defined]
                            if inner.type is BOTTOM:
                                self.flow(args[-1] if p.name in ("default", "named") else info.var, inner)
                    elif p.name in slots:
                        self.flow(slots[p.name], p.info.var)
                    elif p.name == "index":
                        self.flow(INT, p.info.var)


__all__ = ["ContainerMixin", "COMPARISONS"]
