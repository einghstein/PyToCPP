# Python's `string`.  C++: pyrt/mod_string.hpp, namespace py::string.
from _pytocpp import cpp, pure, ref

ascii_lowercase: str
ascii_uppercase: str
ascii_letters: str
digits: str
hexdigits: str
octdigits: str
punctuation: str
whitespace: str
printable: str

@ref
class Template:
    template: str
    def __init__(self, template: str) -> None: ...
    def substitute(self, mapping: Any = None, **kws: Any) -> str: ...
    def safe_substitute(self, mapping: Any = None, **kws: Any) -> str: ...
    def is_valid(self) -> bool: ...
    def get_identifiers(self) -> list[str]: ...

@pure
def capwords(s: str, sep: str = None) -> str: ...
