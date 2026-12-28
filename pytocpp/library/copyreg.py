"""copyreg: pickle() only.  PyToCPP has no pickle, so nothing ever asks for what is registered."""
from typing import Any


def pickle(ob_type: Any, pickle_function: Any, constructor_ob: Any = None) -> None:
    if not callable(pickle_function):
        raise TypeError("reduction functions must be callable")
