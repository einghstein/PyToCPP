# Python's `copy`.  C++: pyrt/mod_copy.hpp, namespace py::copy.
#
# The result has exactly the argument's type.  User classes take part through
# the hook documented at the top of mod_copy.hpp.
from _pytocpp import cpp, pure

class Error(Exception): ...

def copy(x: T) -> T: ...
def deepcopy(x: T) -> T: ...
