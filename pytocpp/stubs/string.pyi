# Python's `string`.  C++: pyrt/mod_string.hpp, namespace py::string.
from _pytocpp import cpp, pure

ascii_lowercase: str
ascii_uppercase: str
ascii_letters: str
digits: str
hexdigits: str
octdigits: str
punctuation: str
whitespace: str
printable: str

@pure
def capwords(s: str, sep: str = None) -> str: ...
