# Python's `enum`.  C++: pyrt/enum.hpp (part of pyrt.hpp), which documents what
# codegen emits for `class Color(Enum)`.
#
# Handled by name in inference and codegen: the members, `auto()`, `Color(1)`,
# `Color["RED"]`, `for c in Color`, `len(Color)`, `x in Color`, `Color.__members__`.
#
# `value` is typed `Any` here; on a user enum its type is ClassInfo.enum_value.
# An operator on two members of one Flag class gives that class (written Self).
# IntEnum and IntFlag members work as int operands in C++ (+ - * // % < == ...,
# subscripts through py::cast<Int>), so those expressions have type int.
from _pytocpp import cpp, pure, ref, subclassable

@ref
@subclassable
@cpp("py::Enum")
class Enum:
    name: str
    value: Any
    _name_: str
    _value_: Any

# What `class C(int, Enum)` and `class C(str, Enum)` stand for: as IntEnum and StrEnum,
# but str() and format() still give "C.NAME".
@ref
@subclassable
@cpp("py::StrMixinEnum")
class _StrMixinEnum(Enum): ...

@ref
@subclassable
@cpp("py::IntMixinEnum")
class _IntMixinEnum(Enum):
    @pure
    def __add__(self, other: int) -> int: ...
    @pure
    def __sub__(self, other: int) -> int: ...
    @pure
    def __mul__(self, other: int) -> int: ...
    @pure
    def __floordiv__(self, other: int) -> int: ...
    @pure
    def __mod__(self, other: int) -> int: ...
    @pure
    def __truediv__(self, other: int) -> float: ...
    @pure
    def __and__(self, other: int) -> int: ...
    @pure
    def __or__(self, other: int) -> int: ...
    @pure
    def __xor__(self, other: int) -> int: ...
    @pure
    def __lshift__(self, other: int) -> int: ...
    @pure
    def __rshift__(self, other: int) -> int: ...
    @pure
    def __neg__(self) -> int: ...
    @pure
    def __invert__(self) -> int: ...

@ref
@subclassable
@cpp("py::IntEnum")
class IntEnum(Enum):
    @pure
    def __add__(self, other: int) -> int: ...
    @pure
    def __sub__(self, other: int) -> int: ...
    @pure
    def __mul__(self, other: int) -> int: ...
    @pure
    def __floordiv__(self, other: int) -> int: ...
    @pure
    def __mod__(self, other: int) -> int: ...
    @pure
    def __truediv__(self, other: int) -> float: ...
    @pure
    def __and__(self, other: int) -> int: ...
    @pure
    def __or__(self, other: int) -> int: ...
    @pure
    def __xor__(self, other: int) -> int: ...
    @pure
    def __lshift__(self, other: int) -> int: ...
    @pure
    def __rshift__(self, other: int) -> int: ...
    @pure
    def __neg__(self) -> int: ...
    @pure
    def __invert__(self) -> int: ...

@ref
@subclassable
@cpp("py::StrEnum")
class StrEnum(Enum): ...

@ref
@subclassable
@cpp("py::Flag")
class Flag(Enum):
    @pure
    def __or__(self, other: Self) -> Self: ...
    @pure
    def __and__(self, other: Self) -> Self: ...
    @pure
    def __xor__(self, other: Self) -> Self: ...
    @pure
    def __invert__(self) -> Self: ...
    @pure
    def __contains__(self, other: Self) -> bool: ...
    @pure
    def __iter__(self) -> Iterator[Self]: ...
    @pure
    def __len__(self) -> int: ...

@ref
@subclassable
@cpp("py::IntFlag")
class IntFlag(Flag): ...

# RED = auto(): codegen emits py_auto("RED") inside the class (see enum.hpp).
def auto() -> int: ...

# Class decorator: codegen emits Color::py_check_unique() after the members.
def unique(cls: T) -> T: ...

# What `class Name(str)` stands for (not an enum): an object with attributes that is a str as well.
@ref
@subclassable
@cpp("py::StrClass")
class _StrClass:
    _str_value: str
