"""C++ spellings of inferred types and the one place where values convert."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..errors import TranslateError
from ..types import (
    ANY, BOOL, BOTTOM, FLOAT, INT, NONE, STR,
    ClassT, Con, FuncT, InstT, ModuleT, Prim, TupleT, Type, TypeLike, nullable, type_of,
)
from .writer import P_COMMA, P_PRIMARY, Ex

if TYPE_CHECKING:
    from .context import Generator

_PRIMS = {
    INT: "py::Int", FLOAT: "double", BOOL: "bool", STR: "py::Str",
    ANY: "py::Any", BOTTOM: "py::Any", NONE: "py::NoneType",
}


def slot(t: TypeLike) -> Type:
    """The type of a storage place: one that only ever holds None is an Any."""
    t = type_of(t)
    return ANY if t in (NONE, BOTTOM) else t


class TypeSpeller:
    """Spells types as seen from inside one C++ namespace."""

    def __init__(self, gen: "Generator", namespace: str) -> None:
        self.gen = gen
        self.namespace = namespace

    def cpp(self, t: TypeLike) -> str:
        """The C++ type of an expression or slot (None becomes NoneType)."""
        t = type_of(t)
        if isinstance(t, Prim):
            return _PRIMS[t]
        if isinstance(t, Con):
            name = t.cls.cpp
            if t.cls.name == "tuple" and t.cls.module == "builtins":
                name = "py::VTuple"
            if t.args:
                name += f"<{', '.join(self.slot(a) for a in t.args)}>"
            return f"py::Ref<{name}>" if t.cls.is_ref else name
        if isinstance(t, TupleT):
            return f"py::Tuple<{', '.join(self.slot(e) for e in t.elems)}>"
        if isinstance(t, FuncT):
            return f"py::Func<{self.signature(t)}>"
        if isinstance(t, InstT):
            return f"py::Ref<{self.class_name(t.cls)}>"
        if isinstance(t, (ClassT, ModuleT)):
            raise TranslateError(f"{t!r} used as a value has no C++ type")
        raise TypeError(f"unknown type {t!r}")

    def slot(self, t: TypeLike) -> str:
        """The C++ type of a variable, field, parameter or container element."""
        return self.cpp(slot(t))

    def variable(self, info) -> str:
        """The C++ type of a local or global variable."""
        return "int" if info in self.gen.native else self.slot(info.var)

    def ret(self, t: TypeLike) -> str:
        """The C++ return type; functions that only return None are void."""
        t = type_of(t)
        return "void" if t is NONE else self.slot(t)

    def signature(self, t: FuncT) -> str:
        return f"{self.ret(t.ret)}({', '.join(self.slot(p) for p in t.params)})"

    def class_name(self, cls) -> str:
        """A user or runtime class name, qualified when needed."""
        if cls.is_stub:
            return cls.cpp
        return self.gen.qualify(cls.module.cpp_namespace, cls.cpp_name, self.namespace,
                                force=self.gen.is_ambiguous_type(cls))

    def same(self, a: TypeLike, b: TypeLike) -> bool:
        a, b = type_of(a), type_of(b)
        return a is b or self.cpp(a) == self.cpp(b)

    # -- conversion --------------------------------------------------------
    def convert(self, ex: Ex, to: TypeLike, explicit: bool = False) -> Ex:
        """``ex`` as a value of type ``to``.

        Conversions C++ performs by itself stay invisible unless ``explicit`` asks
        for an expression whose static type is exactly ``to`` (branches of ``?:``,
        ``auto``, template arguments).
        """
        to = slot(to)
        if ex.void:
            ex = Ex(f"({ex.code}, py::None)", NONE)
        source = ex.ty
        if isinstance(source, FuncT) and ex.raw and to is ANY:
            meta = ex.meta or "{}"
            code = ex.bound or ex.boxed or f"py::func<{self.signature(source)}>({ex.code}, {meta})"
            return Ex(f"py::Any({code})" if explicit else code, ANY)
        if isinstance(source, FuncT) and isinstance(to, FuncT) and ex.raw and ex.bound:
            return Ex(ex.bound, to)
        if isinstance(source, FuncT) and isinstance(to, FuncT) and ex.raw and self._keeps_meta(ex):
            return Ex(f"py::func<{self.signature(source)}>({ex.code}, {ex.meta})", to)
        both_callable = isinstance(source, FuncT) and isinstance(to, FuncT) and ex.raw
        if both_callable or self.same(source, to):
            if explicit and ex.raw:
                return Ex(f"{self.cpp(to)}({ex.code})", to)
            return ex.with_type(to)
        if to is FLOAT and source is INT and ex.raw:
            return Ex(f"double({ex.code})", FLOAT) if ex.native else Ex(ex.code + ".0", FLOAT, ex.prec)
        if isinstance(source, Con) and source.cls.elementwise and to in _FROM_ARRAY:
            return Ex(f"{_FROM_ARRAY[to]}({ex.code})", to)
        if self._implicit(source, to):
            if explicit:
                return Ex(f"{self.cpp(to)}({ex.code})", to)
            return ex.with_type(to)
        return Ex(f"py::cast<{self.cpp(to)}>({ex.code})", to)

    def _keeps_meta(self, ex: Ex) -> bool:
        """Does a py::Func need more than the callable: defaults, *args or its name?"""
        if ex.meta and self.gen.compares_functions and ".same" in ex.meta:
            return True
        return bool(ex.meta) and (self.gen.function_names or any(
            part in ex.meta for part in (".defaults", ".varargs", ".kwargs", ".kwonly", ".type", ".whole")))

    def _implicit(self, source: Type, to: Type) -> bool:
        if to is ANY:
            return True
        if source is NONE:
            return nullable(to)
        if isinstance(source, InstT) and isinstance(to, InstT):
            return to.cls in source.cls.mro
        if isinstance(source, InstT) and isinstance(to, Con):
            return to.cls.is_ref and to.cls in source.cls.mro
        if isinstance(source, Con) and isinstance(to, Con):
            return (source.cls.is_ref and to.cls.is_ref and source.cls is not to.cls
                    and to.cls in source.cls.mro)
        return False


# numpy's numbers as Python's
_FROM_ARRAY = {FLOAT: "py::float_", INT: "py::numpy::index_of", BOOL: "py::truthy"}


def needs_init(t: TypeLike) -> str:
    """Initialiser for a declaration without a value (builtin types have none)."""
    t = type_of(t)
    if t is BOOL:
        return " = false"
    if t is FLOAT:
        return " = 0.0"
    return ""


__all__ = ["TypeSpeller", "slot", "needs_init", "P_COMMA", "P_PRIMARY"]
