"""C++ code generation: an annotated program becomes readable C++20 source files."""
from __future__ import annotations

from ..errors import TranslateError
from ..model import Program
from .context import Generator
from .modules import write_several, write_single


def generate(program: Program) -> dict[str, str]:
    """The generated files by name; the main source file is ``<main>.cpp``."""
    gen = Generator(program)
    try:
        if len(program.modules) == 1:
            return write_single(gen)
        return write_several(gen)
    except TranslateError as error:
        if error.path is None:
            error.path = program.main.path
        raise


__all__ = ["generate"]
