# matplotlib itself.  C++: pyrt/mod_matplotlib.hpp, namespace py::matplotlib.
from _pytocpp import cpp, ref
from matplotlib.pyplot import RcParams

rcParams: RcParams
def use(backend: str, force: Any = True) -> None: ...
