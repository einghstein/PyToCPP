"""Files of programs: from the text to a run."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from . import nodes as n
from .code import Code
from .compiler import Compiler
from .natives import METHODS, NATIVES
from .parser import parse
from .resolver import Resolver, Warning_
from .source import Problem, RuntimeProblem, Source
from .values import Module
from .vm import Machine


def compile_source(source: Source, optimize: bool = True,
                   known: Optional[dict[str, n.Variable]] = None) -> tuple[Code, list[Warning_]]:
    tree = parse(source)
    resolver = Resolver(source, [*NATIVES, "args"], known)
    resolver.program(tree)
    if known is not None:
        known.update(resolver.scope.names)
    return Compiler(source, optimize).program(tree, resolver.main_slots), sorted(resolver.warnings)


class Session:
    """A machine and the files it has loaded."""

    def __init__(self, write: Callable[[str], Any], args: Sequence[str] = (), budget: int = 0,
                 optimize: bool = True) -> None:
        self.machine = Machine({**NATIVES, "args": list(args)}, METHODS, write, self.import_, budget=budget)
        self.optimize = optimize
        self.modules: dict[Path, Module] = {}
        self.loading: list[Path] = []

    def import_(self, path: str, importer: Module) -> Module:
        file = Path(importer.folder) / path
        if file in self.modules:
            return self.modules[file]
        if file in self.loading:
            raise RuntimeProblem("import", f"{file.name} is already being loaded")
        try:
            return self.run(file)
        except OSError as error:
            raise RuntimeProblem("import", f"cannot read {path}: {error.strerror}") from error
        except Problem as problem:
            if isinstance(problem, RuntimeProblem):
                raise
            raise RuntimeProblem("import", f"{file.name}: {problem.message}") from problem

    def run(self, file: Path) -> Module:
        source = Source(str(file), file.read_text(encoding="utf-8"))
        code, _ = compile_source(source, self.optimize)
        module = Module(file.stem, str(file.parent))
        self.loading.append(file)
        try:
            self.machine.execute(code, module)
        finally:
            self.loading.pop()
        self.modules[file] = module
        return module

    def profile(self) -> Counter[tuple[str, str]]:
        """From now on the machine counts its instructions here."""
        self.machine.profile = Counter()
        return self.machine.profile
