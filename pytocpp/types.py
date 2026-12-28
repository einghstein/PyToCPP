"""Type lattice and inference variables.

Every place that can hold a Python value (a variable, a field, a parameter, a
list's elements, ...) owns a ``Var``.  A Var holds a ``Type``; types only ever
move *up* the lattice, so repeated passes over the program reach a fixpoint:

    BOTTOM (nothing known yet)  <  concrete types  <  ANY (dynamic py::Any)

Two rules keep the generated C++ sound when values are aliased:

* Containers are invariant.  When ``list[a]`` flows into a slot that already
  holds ``list[b]``, the element Vars ``a`` and ``b`` are *unified* (union-find),
  so every alias of one list has exactly the same C++ type.
* Whatever flows into ANY is *widened*: a mutable container inside py::Any is
  always the canonical ``list[Any]`` / ``dict[Any, Any]`` / ...
"""
from __future__ import annotations

import itertools
from typing import Any as PyAny, Iterator, Optional, Union


class Type:
    """Base of all types.  Types are immutable; mutability lives in Vars."""

    __slots__ = ()


class Prim(Type):
    __slots__ = ("name",)

    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return self.name


BOTTOM = Prim("<unknown>")
INT = Prim("int")
FLOAT = Prim("float")
BOOL = Prim("bool")
STR = Prim("str")
NONE = Prim("None")
ANY = Prim("Any")


class Con(Type):
    """An instance of a stub (runtime-provided) class: list, dict, deque, Lock...

    ``cls`` is a model.StubClass; ``args`` are its type arguments.  The variable
    length tuple ``tuple[T, ...]`` is Con(stubs["tuple"], (T,)).
    """

    __slots__ = ("cls", "args")

    def __init__(self, cls: PyAny, args: tuple["Var", ...] = ()):
        self.cls = cls
        self.args = tuple(args)

    @property
    def name(self) -> str:
        return self.cls.name

    def __repr__(self) -> str:
        if not self.args:
            return self.cls.name
        return f"{self.cls.name}[{', '.join(map(show, self.args))}]"


class TupleT(Type):
    """Fixed-length heterogeneous tuple (py::Tuple<A, B, ...>)."""

    __slots__ = ("elems",)

    def __init__(self, elems: tuple["Var", ...]):
        self.elems = tuple(elems)

    def __repr__(self) -> str:
        return f"tuple[{', '.join(map(show, self.elems)) or '()'}]"


class FuncT(Type):
    """A callable value with a fixed positional signature (py::Func<R(A...)>)."""

    __slots__ = ("params", "ret", "rest", "least")

    def __init__(self, params: tuple["Var", ...], ret: "Var", rest: tuple["Var", ...] = (),
                 least: Optional[int] = None):
        self.params = tuple(params)
        self.ret = ret
        self.rest = rest        # more parameters, which only dynamic calls can reach
        self.least = len(self.params) if least is None else least   # a class may take fewer

    def __repr__(self) -> str:
        return f"({', '.join(map(show, self.params))}) -> {show(self.ret)}"


class OneOf(Type):
    """Only a fact about a variable, never the type of a value: an object of one of these
    classes, after `isinstance(x, (A, B))` or `case A() | B():`."""

    __slots__ = ("classes", "common")

    def __init__(self, classes: tuple[PyAny, ...]):
        self.classes = classes  # model.ClassInfo
        shared = [c for c in classes[0].mro if not c.is_stub and all(c in o.mro for o in classes)]
        self.common = InstT(shared[0]) if shared else None

    def __repr__(self) -> str:
        return " | ".join(c.name for c in self.classes)


class InstT(Type):
    """An instance of a user class (py::Ref<C>)."""

    __slots__ = ("cls",)

    def __init__(self, cls: PyAny):
        self.cls = cls  # model.ClassInfo

    def __repr__(self) -> str:
        return self.cls.name


class ClassT(Type):
    """A class object used as an expression.  Never stored in a slot: flowing it
    into one converts it to a FuncT constructor (see Solver.flow)."""

    __slots__ = ("cls",)

    def __init__(self, cls: PyAny):
        self.cls = cls  # model.ClassInfo or model.StubClass

    def __repr__(self) -> str:
        return f"type[{self.cls.name}]"


class ModuleT(Type):
    """A module used as an expression; never stored in a slot."""

    __slots__ = ("mod",)

    def __init__(self, mod: PyAny):
        self.mod = mod

    def __repr__(self) -> str:
        return f"module {self.mod.name}"


class Var:
    """A union-find node holding the current type of one slot."""

    __slots__ = ("_parent", "_type", "id", "promised")
    _ids = itertools.count()

    def __init__(self, type: Type = BOTTOM):
        self._parent: Optional[Var] = None
        self._type = type
        self.id = next(Var._ids)
        self.promised = False         # an annotation to trust (--trust-annotations)

    def find(self) -> "Var":
        root = self
        while root._parent is not None:
            root = root._parent
        while self is not root:
            self._parent, self = root, self._parent  # path compression
        return root

    @property
    def type(self) -> Type:
        return self.find()._type

    def __repr__(self) -> str:
        return show(self)


class FixedVar(Var):
    """What a runtime class prescribes, like the counts of a Counter: stored values are
    converted to it."""

    __slots__ = ()


TypeLike = Union[Type, Var]


def type_of(t: TypeLike) -> Type:
    return t.type if isinstance(t, Var) else t


def show(t: TypeLike, _seen: tuple = ()) -> str:
    if isinstance(t, Var):
        root = t.find()
        if root in _seen:
            return "..."
        inner = root._type
        seen = _seen + (root,)
        if isinstance(inner, Con) and inner.args:
            return f"{inner.cls.name}[{', '.join(show(a, seen) for a in inner.args)}]"
        if isinstance(inner, TupleT):
            return f"tuple[{', '.join(show(a, seen) for a in inner.elems) or '()'}]"
        if isinstance(inner, FuncT):
            return f"({', '.join(show(a, seen) for a in inner.params)}) -> {show(inner.ret, seen)}"
        return repr(inner)
    return repr(t)


def children(t: Type) -> Iterator[Var]:
    if isinstance(t, Con):
        yield from t.args
    elif isinstance(t, TupleT):
        yield from t.elems
    elif isinstance(t, FuncT):
        yield from t.params
        yield t.ret


def alike(a: Type, b: Type) -> bool:
    """The same type in every part."""
    if a is b:
        return True
    if isinstance(a, InstT) and isinstance(b, InstT):
        return a.cls is b.cls
    if isinstance(a, Con) and isinstance(b, Con):
        return a.cls is b.cls and all(alike(x.type, y.type) for x, y in zip(a.args, b.args))
    if isinstance(a, TupleT) and isinstance(b, TupleT):
        return len(a.elems) == len(b.elems) and all(alike(x.type, y.type) for x, y in zip(a.elems, b.elems))
    return False


def nullable(t: Type) -> bool:
    """Can the C++ representation of ``t`` hold None as a null handle?"""
    if t in (STR, NONE, ANY):
        return True
    if isinstance(t, Con):
        return t.cls.nullable
    return isinstance(t, (InstT, FuncT))


class Solver:
    """Owns the lattice operations.  ``changed`` is set whenever a Var moves."""

    def __init__(self, fast_float: bool = False):
        self.fast_float = fast_float
        self.changed = False
        # User classes whose instances may sit inside a py::Any: their dunder
        # methods can be called by the runtime with any argument.
        self.boxed: set = set()

    # -- queries ---------------------------------------------------------
    def var(self, t: Type = BOTTOM) -> Var:
        return Var(t)

    # -- mutation --------------------------------------------------------
    def _assign(self, root: Var, t: Type) -> None:
        old = root._type
        if old is t:
            return
        root._type = t
        if not _same(old, t):
            self.changed = True

    def flow(self, src: TypeLike, dst: Var) -> None:
        """Record that a value of type ``src`` is stored into slot ``dst``."""
        s = type_of(src)
        if s is BOTTOM:
            return
        if isinstance(s, ClassT):
            s = s.cls.as_func_type() or ANY
        root = dst.find()
        if s is ANY and root.promised and self._keeps_promise(root._type):
            return                                            # the value is checked where it is stored
        joined = self.join(root._type, s)
        # join() may have unified dst with something else; re-find.
        root = dst.find()
        if joined is ANY:
            # Assign first: widening a cyclic type must find this slot done.
            old = root._type
            self._assign(root, ANY)
            self.widen(old)
            self.widen(s)
            return
        self._assign(root, joined)

    def set_any(self, v: Var, force: bool = False) -> None:
        if force:
            v.find().promised = False
        self.flow(ANY, v)

    def _keeps_promise(self, t: Type) -> bool:
        """Not for numbers and texts: converting could change them, as in True -> 1."""
        if isinstance(t, InstT):
            return True
        if isinstance(t, Con) and t.cls.cpp in ("py::List", "py::Dict", "py::Set"):
            for v in t.args:                                  # inside an Any they hold Any
                if v.type is not ANY:
                    self.set_any(v, force=True)
            return True
        return False

    def unify(self, a: Var, b: Var) -> None:
        """Make two slots one slot (used for the insides of containers)."""
        a, b = a.find(), b.find()
        if a is b:
            return
        ta, tb = a._type, b._type
        b._parent = a
        a.promised |= b.promised
        self.changed = True
        joined = self.join(ta, tb)
        self._assign(a.find(), joined)
        if joined is ANY:
            self.widen(ta)
            self.widen(tb)

    def widen(self, t: Type) -> None:
        """``t`` is about to live inside a py::Any: canonicalise its insides."""
        if isinstance(t, Con):
            for v in t.args:
                if t.cls.covariant:
                    # Immutable or lazy: converted element by element.
                    self.widen_inner(v)
                elif v.type is not ANY:
                    self.set_any(v)
        elif isinstance(t, TupleT):
            for v in t.elems:
                self.widen_inner(v)
        elif isinstance(t, FuncT):
            for v in (*t.params, *t.rest):
                if v.type is not ANY:
                    self.set_any(v, force=True)
            self.widen_inner(t.ret)
        elif isinstance(t, InstT):
            if t.cls not in self.boxed:
                self.boxed.add(t.cls)
                self.changed = True

    _widening: set

    def widen_inner(self, v: Var) -> None:
        active = self.__dict__.setdefault("_widening", set())
        root = v.find()
        if root in active:
            return
        active.add(root)
        try:
            self.widen(root._type)
        finally:
            active.discard(root)

    # -- join ------------------------------------------------------------
    def join(self, a: Type, b: Type) -> Type:
        """Least upper bound.  May unify Vars inside ``a`` and ``b``.

        When the result is ANY the caller must widen both inputs (flow and
        unify do this).
        """
        if a is b:
            return a
        if a is BOTTOM:
            return b
        if b is BOTTOM:
            return a
        if a is ANY or b is ANY:
            return ANY
        if a is NONE:
            return b if nullable(b) else self._optional_tuple(b)
        if b is NONE:
            return a if nullable(a) else self._optional_tuple(a)
        if isinstance(a, Prim) or isinstance(b, Prim):
            if self.fast_float and {a, b} == {INT, FLOAT}:
                return FLOAT
            return ANY
        if isinstance(a, TupleT) and isinstance(b, TupleT):
            if len(a.elems) == len(b.elems):
                for x, y in zip(a.elems, b.elems):
                    self.unify(x, y)
                return a
            return self._to_var_tuple(a, b)
        if isinstance(a, TupleT) or isinstance(b, TupleT):
            tup, other = (a, b) if isinstance(a, TupleT) else (b, a)
            if isinstance(other, Con) and other.cls.name == "tuple":
                for v in tup.elems:
                    self.unify(other.args[0], v)
                return other
            return ANY
        if isinstance(a, Con) and isinstance(b, Con) and a.cls is b.cls:
            for x, y in zip(a.args, b.args):
                self.unify(x, y)
            return a
        if isinstance(a, FuncT) and isinstance(b, FuncT):
            count = min(len(a.params), len(b.params))
            least = max(a.least, b.least)
            if least > count:
                return ANY
            for x, y in zip(a.params, b.params):
                self.unify(x, y)
            self.unify(a.ret, b.ret)
            rest = list(a.rest)
            for v in (*a.params[count:], *b.params[count:], *b.rest):
                if all(v.find() is not w.find() for w in rest):
                    rest.append(v)
            if len(a.params) == count and len(rest) == len(a.rest) and least == a.least:
                return a
            return FuncT(a.params[:count], a.ret, tuple(rest), least)
        if isinstance(a, (Con, InstT)) and isinstance(b, (Con, InstT)):
            return self._join_classes(a, b)
        return ANY

    var_tuple_class: PyAny = None  # set by the stub loader: StubClass "tuple"

    def _optional_tuple(self, t: Type) -> Type:
        """``(x, y)`` or None: py::VTuple<T> can be null, if the items have one type."""
        if not isinstance(t, TupleT) or not t.elems:
            return ANY
        known = [e.type for e in t.elems if e.type is not BOTTOM]
        if any(k is NONE or not _same(k, known[0]) for k in known):
            return ANY
        for e in t.elems[1:]:
            self.unify(t.elems[0], e)
        return Con(self.var_tuple_class, (t.elems[0],))

    def _to_var_tuple(self, a: TupleT, b: TupleT) -> Type:
        elems = a.elems + b.elems
        if not elems:
            return a
        for v in elems[1:]:
            self.unify(elems[0], v)
        return Con(self.var_tuple_class, (elems[0],))

    def _join_classes(self, a: Type, b: Type) -> Type:
        """Nearest common base class, or ANY when only ``object`` is shared."""
        b_mro = list(b.cls.mro)
        for base in a.cls.mro:
            if base in b_mro and not base.is_object:
                ta, tb = _upcast(a, base), _upcast(b, base)
                if ta is None or tb is None:
                    return ANY
                if isinstance(ta, Con):
                    for x, y in zip(ta.args, tb.args):
                        self.unify(x, y)
                return ta
        return ANY

    # -- finalisation ----------------------------------------------------
    def break_cycles(self, v: Var) -> bool:
        """Infinite types (x = [x]) have no C++ spelling: make them ANY."""
        return self._cyc(v.find(), [], set())

    def _cyc(self, root: Var, stack: list, done: set) -> bool:
        if root in done:
            return False
        if root in stack:
            self.set_any(root)
            return True
        stack.append(root)
        for child in list(children(root._type)):
            if self._cyc(child.find(), stack, done):
                stack.pop()
                return True
        stack.pop()
        done.add(root)
        return False


def _upcast(t: Type, base: PyAny) -> Optional[Type]:
    """View ``t`` as an instance of ``base`` (a class in its MRO)."""
    if t.cls is base:
        return t
    if getattr(base, "is_stub", False):
        if not base.type_params:
            return Con(base, ())
        # Generic stub bases share their type parameters positionally
        # (defaultdict[K, V] -> dict[K, V]); Counter[T] is dict[T, int].
        mapped = t.cls.base_args(t, base) if isinstance(t, Con) else None
        return Con(base, mapped) if mapped is not None else None
    return InstT(base)


def _same(a: Type, b: Type) -> bool:
    if a is b:
        return True
    if type(a) is not type(b):
        return False
    if isinstance(a, Con):
        return a.cls is b.cls and all(
            x.find() is y.find() for x, y in zip(a.args, b.args)
        )
    if isinstance(a, TupleT):
        return len(a.elems) == len(b.elems) and all(
            x.find() is y.find() for x, y in zip(a.elems, b.elems)
        )
    if isinstance(a, FuncT):
        return (
            len(a.params) == len(b.params)
            and all(x.find() is y.find() for x, y in zip(a.params, b.params))
            and a.ret.find() is b.ret.find()
            and (len(a.rest), a.least) == (len(b.rest), b.least)
        )
    if isinstance(a, (InstT, ClassT)):
        return a.cls is b.cls
    return False
