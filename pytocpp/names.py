"""Turning Python identifiers into safe C++ identifiers."""
from __future__ import annotations

from pathlib import Path

_RESERVED = set(
    """
alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t
char16_t char32_t class compl concept const consteval constexpr constinit const_cast
continue co_await co_return co_yield decltype default delete do double dynamic_cast else
enum explicit export extern false float for friend goto if inline int long mutable
namespace new noexcept not not_eq nullptr operator or or_eq private protected public
register reinterpret_cast requires return short signed sizeof static static_assert
static_cast struct switch template this thread_local throw true try typedef typeid
typename union unsigned using virtual void volatile wchar_t while xor xor_eq
final override import module
NULL EOF BUFSIZ RAND_MAX assert errno stdin stdout stderr major minor linux unix
signals slots emit INFINITY NAN HUGE_VAL SEEK_SET SEEK_CUR SEEK_END
I complex imaginary
main std py Object
""".split()
)
# `ECHO = 1`, `class Flow: OVERFLOW = 2`: C headers define such names, too.
_RESERVED.update((Path(__file__).parent / "c_macros.txt").read_text(encoding="utf-8").partition("\n")[2].split())


def cpp_ident(name: str) -> str:
    """A C++-safe spelling of a Python identifier.  Injective in practice."""
    if not name.isascii():
        name = "".join(c if c.isascii() else f"_u{ord(c):x}_" for c in name)
    if name[:1] == "_" and name[1:2].isupper() and "__" in name:
        name = name[1:]       # self.__x in class A is _A__x; C++ keeps _A... for itself
    if name in _RESERVED or name.startswith("py_"):
        return name + "_"
    if name.endswith("_") and name.rstrip("_") in _RESERVED:
        return name + "_"  # keep `class_` distinct from a renamed `class`
    return name


# A module becomes a C++ namespace at the global level, where the C library already is.
_C_GLOBALS = set(
    """
abort abs acos alarm asin atan atof atoi atol bcmp bcopy bsearch bzero calloc cbrt ceil chdir
chown clock close ctime daylight difftime div dup environ erf exec exit exp fabs fcntl ffs
finite floor fma fmod fork free frexp fstat gamma getenv getopt gets hypot index isinf isnan
j0 j1 jn kill labs ldexp ldiv lgamma link log log10 log2 logb lseek malloc memcpy memset
mkdir mktime modf nan open optarg opterr optind pause pipe poll pow printf puts qsort raise
rand random read realloc remainder remove rename rindex rint rmdir round scalb scanf select
signal significand sin sinh sleep sqrt srand stat strlen sync system tan tanh tgamma time
timezone tmpfile trunc truncate ttyname tzname unlink uname utime wait write y0 y1 yn yield
cos cosh acosh asinh atanh
""".split()
)


def namespace_ident(name: str) -> str:
    """The namespace of a module (or its top-level package)."""
    return name + "_" if name in _C_GLOBALS else cpp_ident(name)
