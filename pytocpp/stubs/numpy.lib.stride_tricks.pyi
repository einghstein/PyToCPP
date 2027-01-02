# Python's `numpy.lib.stride_tricks`: a part of it.  C++: pyrt/mod_numpy.hpp, namespace py::numpy.
from _pytocpp import cpp
from numpy import ndarray

@cpp("py::numpy::sliding_window_view")
def sliding_window_view(x: A, window_shape: Any, axis: Any = None) -> ndarray: ...
@cpp("py::numpy::broadcast_to_")
def broadcast_to(array: A, shape: S) -> ndarray: ...
