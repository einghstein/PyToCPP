"""In which order does __init__ give an object its attributes?

vars(x) lists them in that order.  It is known when the attributes are set by the statements
of __init__ one after the other, also through super().__init__() and methods called there.
``attribute_order`` raises Unordered, with the reason, for any other class.
"""
from __future__ import annotations

import ast
from typing import Iterable, Optional

from ..model import ClassInfo, FuncInfo, Program, StubClass, StubFunc, VarInfo

_PLAIN_BASES = {"object", "ABC", "Protocol", "Generic"}


class Unordered(Exception):
    pass


def attribute_order(program: Program, cls: ClassInfo) -> list[tuple[str, VarInfo]]:
    return _Walk(program, cls).run()


class _Facts:
    """What the whole program does to attributes; found in one walk, asked for every class."""

    def __init__(self, program: Program) -> None:
        self.with_types: set[str] = set()                     # Box[int](1)
        self.deleted: dict[str, None] = {}                    # del x.name, in this order
        self.stored: set[str] = set()                         # x.name = 1, where x is not self
        self.adds_notes = False
        self.uses_setattr = False
        for module in program.modules:
            for node in ast.walk(module.tree):
                if isinstance(node, ast.Call):
                    self.uses_setattr |= _is_name(node.func, "setattr")
                    if isinstance(node.func, ast.Subscript):
                        self.with_types.add(_last_name(node.func.value))
                elif isinstance(node, ast.Delete):
                    self.deleted.update((t.attr, None) for t in node.targets if isinstance(t, ast.Attribute))
                elif isinstance(node, ast.Attribute):
                    self.adds_notes |= node.attr == "add_note"
                    if isinstance(node.ctx, ast.Store) and not getattr(node.value, "is_self", False):
                        self.stored.add(node.attr)

    @staticmethod
    def of(program: Program) -> _Facts:
        if program.attribute_facts is None:
            program.attribute_facts = _Facts(program)
        return program.attribute_facts


def _self_name(func: FuncInfo) -> Optional[str]:
    args = func.node.args
    first = [*args.posonlyargs, *args.args][:1]
    return first[0].arg if first else None


class _Walk:
    def __init__(self, program: Program, cls: ClassInfo) -> None:
        self.program = program
        self.cls = cls
        self.fields = {n: i for c in cls.mro if not c.is_stub for n, i in c.fields.items() if n != "_contents"}
        self.known: list[str] = []
        self.calls: list[FuncInfo] = []                       # being walked
        self.left_at: Optional[int] = None                    # a `return` in a branch: how many were set

    def fail(self, name: str, why: str) -> None:
        raise Unordered(f"attribute '{name}' of class '{self.cls.name}' {why}")

    def run(self) -> list[tuple[str, VarInfo]]:
        self._refuse_special()
        self._constructor(0)
        for name in self.fields:
            if name not in self.known:
                self.fail(name, "is not set by a statement of __init__() that always runs")
        if self.left_at is not None and self.left_at < len(self.known):
            self.fail(self.known[self.left_at], "is not set when __init__() returns early")
        return [(n, self.fields[n]) for n in self.known]

    def _refuse_special(self) -> None:
        cls = self.cls
        if cls.is_enum or cls.is_namedtuple:
            raise Unordered(f"'{cls.name}' is {'an enum' if cls.is_enum else 'a named tuple'}")
        names = set()
        for c in cls.mro:
            if c.is_stub:
                if not (c.is_object or c.name in _PLAIN_BASES or getattr(c, "is_exception", False)):
                    raise Unordered(f"'{cls.name}' derives from {c.name}, which has attributes of its own")
                continue
            names.add(c.node.name)
            slots = any(isinstance(n, ast.Name) and n.id == "__slots__" for s in c.node.body
                        if isinstance(s, (ast.Assign, ast.AnnAssign)) for n in ast.walk(s))
            if slots or c.dataclass_opts.get("slots"):
                raise Unordered(f"'{c.name}' has __slots__")
            for prop in c.properties.values():
                if prop.cached:
                    raise Unordered(f"'{c.name}' has a cached_property, which is added when it is first used")
        facts = _Facts.of(self.program)
        if names & facts.with_types:
            raise Unordered(f"'{cls.name}' is created with type arguments, which adds __orig_class__")
        for name in facts.deleted:
            if name in self.fields:
                self.fail(name, "is deleted somewhere")
        if cls.is_exception and facts.adds_notes:
            raise Unordered("the program uses add_note(), which adds __notes__ to exceptions")

    # -- what runs -----------------------------------------------------------
    def _constructor(self, start: int, name: str = "__init__") -> None:
        """The first ``name`` of the MRO from position ``start``."""
        for c in self.cls.mro[start:]:
            if c.is_stub:
                if name == "__init__" and (c.is_object or getattr(c, "is_exception", False)):
                    return                                    # does not go on to the next class
                continue
            if name in c.methods:
                self._method(c.methods[name])
                return
            if name == "__init__" and c.is_dataclass and c.dataclass_opts.get("init", True):
                for p in c.stored_fields:
                    if p.init or p.default_factory:
                        self._add(p.name)
                self._constructor(0, "__post_init__")
                return

    def _method(self, func: FuncInfo) -> None:
        if func in self.calls:
            raise Unordered(f"{func.qualname}() calls itself while the object is made")
        self.calls.append(func)
        self._block(func.node.body, func, top=True)
        self.calls.pop()

    def _add(self, name: str) -> None:
        if name in self.fields and name not in self.known:
            self.known.append(name)

    def _block(self, body: list[ast.stmt], func: FuncInfo, top: bool = False) -> bool:
        """Walks statements that run one after the other; False when they do not reach the end."""
        for stmt in body:
            if isinstance(stmt, ast.Raise):
                return False
            if isinstance(stmt, ast.Return):
                if stmt.value is not None:
                    self._check(stmt.value, func)
                if len(self.calls) > 1 and not top:
                    self._rest_of(func, stmt)
                elif not top:
                    self.left_at = len(self.known) if self.left_at is None else min(self.left_at, len(self.known))
                return False
            self._statement(stmt, func)
        return True

    def _rest_of(self, func: FuncInfo, stmt: ast.stmt) -> None:
        """A helper method that returns in the middle: what it still sets must be known already."""
        self._pending(self._stores(func), f"is not set when {func.qualname}() returns early")

    def _statement(self, stmt: ast.stmt, func: FuncInfo) -> None:
        me = _self_name(func)
        if isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if stmt.value is None:
                return
            if not isinstance(stmt.value, ast.Lambda):
                self._check(stmt.value, func)
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            for target in targets:
                self._target(target, func)
        elif isinstance(stmt, ast.If):
            const = getattr(stmt, "const", None)
            if const is not None:
                self._block(stmt.body if const else stmt.orelse, func)
                return
            self._check(stmt.test, func)
            before = list(self.known)
            ends = []
            for branch in (stmt.body, stmt.orelse):
                self.known = list(before)
                if self._block(branch, func):
                    ends.append(self.known)
            if len(ends) == 2 and ends[0] != ends[1]:
                odd = next(n for a, b in (ends, ends[::-1]) for n in a if n not in b or a.index(n) != b.index(n))
                self.fail(odd, "is not set at the same place in both branches of an `if`")
            self.known = ends[0] if ends else before
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            self._call(stmt.value, func, me)
        elif isinstance(stmt, (ast.Pass, ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)):
            pass
        else:
            names = {n.attr for n in ast.walk(stmt) if isinstance(n, ast.Attribute) and _is_name(n.value, me)
                     and isinstance(n.ctx, ast.Store)}
            self._pending(names, "is set inside a loop, `with` or `try`")
            self._check(stmt, func)

    def _target(self, target: ast.expr, func: FuncInfo) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self._target(item, func)
        elif isinstance(target, ast.Starred):
            self._target(target.value, func)
        elif isinstance(target, ast.Attribute) and _is_name(target.value, _self_name(func)):
            found = self.cls.lookup(target.attr)
            if found is not None and found[1] == "property" and found[2].setter is not None:
                self._method(found[2].setter)
            else:
                self._add(target.attr)
        else:
            self._check(target, func)

    def _call(self, call: ast.Call, func: FuncInfo, me: Optional[str]) -> None:
        for arg in [*call.args, *(k.value for k in call.keywords)]:
            if not _is_name(arg, me):
                self._check(arg, func)
        callee = call.func
        if isinstance(callee, ast.Attribute):
            owner = callee.value
            if isinstance(owner, ast.Call) and _is_name(owner.func, "super"):
                self._constructor(self.cls.mro.index(func.cls) + 1, callee.attr)
                return
            if _is_name(owner, me):
                found = self.cls.lookup(callee.attr)
                if found is not None and found[1] == "method" and found[2].kind == "method":
                    self._method(found[2])
                    return
            base = getattr(owner, "sym", None)
            if isinstance(base, ClassInfo) and base in self.cls.mro and call.args and _is_name(call.args[0], me):
                self._constructor(self.cls.mro.index(base), callee.attr)
                return
            if isinstance(base, StubClass) and callee.attr == "__init__":
                return
        self._check(call, func)

    # -- what may happen on the way ----------------------------------------------
    def _pending(self, names: Iterable[str], why: str) -> None:
        names = set(names)
        for name in self.fields:                              # not in the order of a set, which varies
            if name in names and name not in self.known:
                self.fail(name, why)

    def _check(self, tree: ast.AST, func: FuncInfo) -> None:
        """Nothing in ``tree`` may set an attribute that has no place yet."""
        me = _self_name(func)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and _is_name(node.value, me):
                self._pending(self._stores_of(node.attr), "is set by a method called inside an expression")
            elif isinstance(node, ast.Call):
                given = [*node.args, *(k.value for k in node.keywords)]
                if not any(_is_name(n, me) for a in given for n in ast.walk(a)
                           if not isinstance(a, ast.Attribute)):
                    continue
                target = getattr(getattr(node, "call", None), "target", None)
                if target == "setattr":
                    self._pending(self.fields, "may be set by setattr()")
                elif not isinstance(target, (str, StubFunc, StubClass)):
                    self._pending(self._others(), "may be set by a function that __init__() gives the object to; "
                                                  "set all attributes first")

    def _stores_of(self, name: str) -> set[str]:
        found = self.cls.lookup(name)
        if found is None:
            return set()
        if found[1] == "method":
            return self._stores(found[2])
        return self._stores(found[2].getter) if found[1] == "property" else set()

    def _stores(self, func: FuncInfo, seen: Optional[set[FuncInfo]] = None) -> set[str]:
        """The attributes a method sets, also through other methods of the object."""
        seen = set() if seen is None else seen
        if func in seen or func.kind in ("staticmethod", "classmethod"):
            return set()
        seen.add(func)
        me, out = _self_name(func), set()
        for node in ast.walk(func.node):
            if isinstance(node, ast.Attribute) and _is_name(node.value, me):
                if isinstance(node.ctx, ast.Store):
                    out.add(node.attr)
                found = self.cls.lookup(node.attr)
                if found is not None and found[1] == "method":
                    out |= self._stores(found[2], seen)
                elif found is not None and found[1] == "property":
                    for part in (found[2].getter, found[2].setter):
                        out |= self._stores(part, seen) if part is not None else set()
            elif isinstance(node, ast.Call) and _is_name(node.func, "setattr"):
                out |= set(self.fields)
        return out

    def _others(self) -> set[str]:
        """Attributes that anything but a constructor sets."""
        out: set[str] = set()
        for c in self.cls.mro:
            for func in [] if c.is_stub else c.methods.values():
                if func.name not in ("__init__", "__post_init__"):
                    out |= self._stores(func)
        facts = _Facts.of(self.program)
        return set(self.fields) if facts.uses_setattr else out | facts.stored


def _is_name(node: ast.AST, name: Optional[str]) -> bool:
    return isinstance(node, ast.Name) and node.id == name


def _last_name(node: ast.expr) -> Optional[str]:
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
