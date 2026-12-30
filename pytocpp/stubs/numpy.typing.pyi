# Python's `numpy.typing`: names for annotations.  NDArray[np.float64] is any ndarray here.
from _pytocpp import cpp
from numpy import ndarray

NDArray = ndarray
ArrayLike: Any
DTypeLike: Any
