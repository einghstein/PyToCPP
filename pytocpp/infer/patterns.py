"""Type expressions: annotations of the program and signatures of the stubs.

Both are parsed into the same small pattern language, which can be turned into a
type, or matched against an argument's type (stubcalls.py).
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..model import ClassInfo, ModuleInfo, Special, StubClass, StubFunc, StubModule, TypeAlias
from ..stubs import StubRegistry, is_type_var
from ..types import (
    ANY, BOOL, FLOAT, INT, NONE, STR, Con, FuncT, InstT, TupleT, Type, Var, type_of,
)
from .symbols import Lookup, Scope


@dataclass(frozen=True, eq=False)
class Pattern:
    pass


@dataclass(frozen=True, eq=False)
class PAny(Pattern):
    """`Any`: boxed.  In annotations of the program: says nothing."""


@dataclass(frozen=True, eq=False)
class PPrim(Pattern):
    type: Type                          # INT FLOAT BOOL STR NONE


@dataclass(frozen=True, eq=False)
class PVar(Pattern):
    name: str


@dataclass(frozen=True, eq=False)
class PUnion(Pattern):
    members: tuple[Pattern, ...]


@dataclass(frozen=True, eq=False)
class PClass(Pattern):
    cls: Any                            # StubClass or ClassInfo
    args: tuple[Pattern, ...] = ()


@dataclass(frozen=True, eq=False)
class PTuple(Pattern):
    elems: tuple[Pattern, ...]


@dataclass(frozen=True, eq=False)
class PIterable(Pattern):
    elem: Pattern


@dataclass(frozen=True, eq=False)
class PMapping(Pattern):
    key: Pattern
    value: Pattern


@dataclass(frozen=True, eq=False)
class PCallable(Pattern):
    params: Optional[tuple[Pattern, ...]]   # None: `...`
    ret: Pattern


@dataclass(frozen=True, eq=False)
class PSelf(Pattern):
    pass


ANYTHING = PAny()
_PRIMS = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}
_ALIASES = {"List": "list", "Dict": "dict", "Set": "set", "FrozenSet": "frozenset",
            "Tuple": "tuple"}
_COLLECTIONS = {"Deque": "deque", "DefaultDict": "defaultdict", "Counter": "Counter",
                "OrderedDict": "OrderedDict", "ChainMap": "ChainMap"}
_ITERABLES = {"Iterable", "Sequence", "Collection", "Container", "AbstractSet", "MutableSequence",
              "MutableSet", "Reversible", "KeysView", "ValuesView"}
_MAPPINGS = {"Mapping", "MutableMapping"}


class PatternParser:
    """Turns annotation syntax into patterns; ``find`` resolves names."""

    def __init__(self, registry: StubRegistry, find: Callable[[ast.expr], Any], stub: bool,
                 self_cls: Optional[ClassInfo] = None):
        self.registry = registry
        self.find = find
        self.stub = stub
        self.self_cls = self_cls
        self.depth = 0

    def parse(self, node: Optional[ast.expr]) -> Pattern:
        if node is None:
            return ANYTHING
        if isinstance(node, ast.Constant):
            if node.value is None:
                return PPrim(NONE)
            if isinstance(node.value, str):
                try:
                    return self.parse(ast.parse(node.value, mode="eval").body)
                except SyntaxError:
                    return ANYTHING
            return ANYTHING
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self._union([self.parse(node.left), self.parse(node.right)])
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self._plain(node)
        if isinstance(node, ast.Subscript):
            return self._generic(node)
        return ANYTHING

    def _union(self, members: list[Pattern]) -> Pattern:
        flat: list[Pattern] = []
        for m in members:
            flat += m.members if isinstance(m, PUnion) else [m]
        if any(isinstance(m, PAny) for m in flat) and not self.stub:
            return ANYTHING
        return flat[0] if len(flat) == 1 else PUnion(tuple(flat))

    def _symbol(self, node: ast.expr) -> Any:
        if self.stub and isinstance(node, ast.Name) and is_type_var(node.id):
            found = self.find(node)
            return found if isinstance(found, StubClass) else node.id
        return self.find(node)

    def _plain(self, node: ast.expr) -> Pattern:
        symbol = self._symbol(node)
        name = getattr(node, "id", None) or getattr(node, "attr", "")
        if isinstance(symbol, str):
            return PVar(symbol)
        if isinstance(symbol, TypeAlias):
            return self._alias(symbol)
        if isinstance(symbol, (ClassInfo, StubClass)):
            return self._class(symbol, ())
        if isinstance(symbol, Special) or self.stub:
            return self._special(symbol.name if isinstance(symbol, Special) else name, [])
        return ANYTHING

    def _alias(self, alias: TypeAlias) -> Pattern:
        if alias.expr is None or self.depth > 20:
            return ANYTHING
        saved, self.depth = self.find, self.depth + 1
        if alias.scope is not None:
            lookup: Lookup = self.registry.lookup             # type: ignore[attr-defined]
            self.find = lambda n: lookup.static(n, alias.scope)
        try:
            return self.parse(alias.expr)
        finally:
            self.find, self.depth = saved, self.depth - 1

    def _class(self, cls: Any, args: tuple[Pattern, ...]) -> Pattern:
        if isinstance(cls, ClassInfo):
            return ANYTHING if cls.is_protocol else PClass(cls)
        if cls.module == "builtins":
            if cls.name in _PRIMS:
                return PPrim(_PRIMS[cls.name])
            if cls.is_object:
                return ANYTHING
            if cls.name == "tuple":
                if len(args) == 2 and args[1] is ELLIPSIS:
                    return PClass(cls, (args[0],))
                return PTuple(args) if args else PClass(cls, (ANYTHING,))
        wanted = len(cls.type_params)                       # `re.Pattern[str]` has one too many
        return PClass(cls, tuple(args[:wanted]) + (ANYTHING,) * (wanted - len(args)))

    def _generic(self, node: ast.Subscript) -> Pattern:
        inner = list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]
        symbol = self._symbol(node.value)
        name = getattr(node.value, "id", None) or getattr(node.value, "attr", "")
        if isinstance(symbol, StubClass):
            if symbol.name == "type":
                return ANYTHING
            args = tuple(ELLIPSIS if isinstance(a, ast.Constant) and a.value is ... else self.parse(a)
                         for a in inner)
            if symbol.name == "tuple" and len(args) == 1 and isinstance(inner[0], ast.Tuple):
                args = ()
            return self._class(symbol, args)
        if isinstance(symbol, ClassInfo):
            return self._class(symbol, ())
        if isinstance(symbol, TypeAlias):
            return self._alias(symbol)
        if isinstance(symbol, Special) or self.stub:
            return self._special(symbol.name if isinstance(symbol, Special) else name, inner)
        return ANYTHING

    def _special(self, name: str, args: list[ast.expr]) -> Pattern:
        if name in _ALIASES:
            cls = self.registry.cls(_ALIASES[name])
            parsed = tuple(ELLIPSIS if isinstance(a, ast.Constant) and a.value is ... else self.parse(a)
                           for a in args)
            return self._class(cls, parsed)
        if name in _COLLECTIONS:
            module = self.registry.module("collections")
            return self._class(module.classes[_COLLECTIONS[name]],    # type: ignore[union-attr]
                               tuple(map(self.parse, args)))
        if name == "Optional":
            return self._union([self.parse(args[0]) if args else ANYTHING, PPrim(NONE)])
        if name == "Union":
            return self._union([self.parse(a) for a in args])
        if name == "Callable":
            if len(args) != 2:
                return ANYTHING
            ret = self.parse(args[1])
            if isinstance(args[0], ast.List):
                return PCallable(tuple(self.parse(a) for a in args[0].elts), ret)
            return PCallable(None, ret) if self.stub else ANYTHING
        if name in ("Iterator", "Generator"):
            elem = self.parse(args[0]) if args else ANYTHING
            return PClass(self.registry.cls("Iterator"), (elem,))
        if name in ("Final", "ClassVar", "Annotated", "Required"):
            return self.parse(args[0]) if args else ANYTHING
        if name == "Literal":
            kinds = {type(a.value) for a in args if isinstance(a, ast.Constant)}
            table = {int: INT, str: STR, bool: BOOL, type(None): NONE}
            found: list[Pattern] = [PPrim(table[k]) for k in kinds if k in table]
            if bytes in kinds:
                found.append(PClass(self.registry.cls("bytes")))
            return self._union(found or [ANYTHING])
        if name == "Self":
            return PSelf() if self.stub else PClass(self.self_cls) if self.self_cls else ANYTHING
        if name in ("Text", "LiteralString"):
            return PPrim(STR)
        if self.stub:
            if name in _ITERABLES:
                return PIterable(self.parse(args[0]) if args else ANYTHING)
            if name in _MAPPINGS:
                return PMapping(*(self.parse(a) for a in args)) if len(args) == 2 else ANYTHING
        return ANYTHING


ELLIPSIS = PAny()


class PatternSource:
    """Parses and remembers the pattern of every annotation."""

    def __init__(self, registry: StubRegistry, lookup: Lookup):
        self.registry = registry
        self.lookup = lookup
        registry.lookup = lookup                              # type: ignore[attr-defined]
        self._stub: dict[int, tuple[ast.AST, Pattern]] = {}

    def stub(self, node: Optional[ast.expr], module: StubModule) -> Pattern:
        if node is None:
            return PPrim(NONE)
        found = self._stub.get(id(node))
        if found is None:
            scope = module.scope                              # type: ignore[attr-defined]

            def find(n: ast.expr) -> Any:
                return scope.get(n.id) if isinstance(n, ast.Name) else None

            found = (node, PatternParser(self.registry, find, stub=True).parse(node))
            self._stub[id(node)] = found
        return found[1]

    def user(self, node: Optional[ast.expr], scope: Scope,
             self_cls: Optional[ClassInfo] = None) -> Pattern:
        def find(n: ast.expr) -> Any:
            return self.lookup.static(n, scope)
        return PatternParser(self.registry, find, stub=False, self_cls=self_cls).parse(node)

    def seed(self, pattern: Pattern) -> Var:
        """A fresh slot holding what an annotation promises; BOTTOM where it says nothing."""
        return Var(self._type(pattern))

    def _type(self, p: Pattern) -> Type:
        from ..types import BOTTOM
        if isinstance(p, PPrim):
            return p.type
        if isinstance(p, PClass):
            return InstT(p.cls) if isinstance(p.cls, ClassInfo) else \
                Con(p.cls, tuple(self.seed(a) for a in p.args))
        if isinstance(p, PTuple):
            return TupleT(tuple(self.seed(e) for e in p.elems))
        if isinstance(p, PCallable) and p.params is not None:
            return FuncT(tuple(self.seed(e) for e in p.params), self.seed(p.ret))
        return BOTTOM


__all__ = [n for n in dir() if n.startswith("P")] + ["ANYTHING", "ELLIPSIS", "type_of",
                                                     "ModuleInfo", "StubFunc"]
