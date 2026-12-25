# Python's `pygame`: a part of it, on SDL2.  C++: pyrt/mod_pygame.hpp, namespace py::pygame.
from _pytocpp import cpp, prop, pure, ref
from pygame.rect import Rect
from pygame.color import Color
from pygame.math import Vector2, Vector3
from pygame.surface import Surface
from pygame.locals import *

Rect = Rect
Color = Color
Vector2 = Vector2
Vector3 = Vector3
Surface = Surface

class error(RuntimeError): ...

ver: str

def init() -> tuple[int, int]: ...
def quit() -> None: ...
def get_init() -> bool: ...
def get_error() -> str: ...
def get_sdl_version() -> tuple[int, int, int]: ...
