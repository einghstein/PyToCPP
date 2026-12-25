# Python's `types`: only SimpleNamespace.  C++: pyrt/mod_types.hpp, namespace py::types.
from _pytocpp import open, ref

@ref
@open
class SimpleNamespace:
    def __init__(self, **kwargs: Any) -> None: ...
