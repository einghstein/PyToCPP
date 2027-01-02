"""Finding and parsing the program: the main file and every module it imports.

Annotates import statements (all plain attributes on the AST node):

  Import       .bindings: [(bound name, ModuleInfo | StubModule)]
  ImportFrom   .module_obj: ModuleInfo | StubModule | None,
               .submodules: {name: ModuleInfo} for `from package import module`
  both         .init_modules: [ModuleInfo] whose top-level code this import runs (once),
                              in order
               .type_only: True below `if TYPE_CHECKING:` (nothing runs)
  If, IfExp, While   .const: True / False when decided before running, else None
"""
from __future__ import annotations

import ast
import os
import re
import sys
import warnings
from pathlib import Path
from typing import Iterator, Optional, Union

from .abcs import add_mixins
from .async_code import rewrite_async
from .errors import TranslateError
from .model import ModuleInfo, StubModule
from .names import namespace_ident
from .package_habits import bytes_io_check, bytes_io_classes, calling_file, callers, class_asserts, \
    closing_finalizers, deleted_imports, hashed_class, imports_package, listed_variables, main_module, method_aliases, not_frozen, \
    pattern_methods, python_2_names, turned_on, usual_not_equal
from .plainer import plainer
from .str_classes import plain_str_classes
from .tuple_classes import plain_tuple_classes
from .packages import Needed, drop_dead_branches, fail_missing_imports, find_installed, is_compiled, package_condition, plain_new_types, separate_imports, site_folders, spell_out_vars, split_imports
from .stubs import StubRegistry
from .unit_tests import list_tests

AnyModule = Union[ModuleInfo, StubModule]

C_EXTENSIONS = set("""scipy pandas torch tensorflow sklearn cv2 PIL jax numba
cython lxml psycopg2 pygame h5py sympy networkx""".split())
LIBRARY = Path(__file__).resolve().parent / "library"        # standard modules written in Python
STANDARD = Path(os.__file__).resolve().parent
FROM_PYTHON = ("html.parser", "_markupbase")                 # translated like an installed package, from Python's own file
_NEVER_SHADOWED = {"sys", "time", "builtins", "typing", "abc"}


def static_condition(test: ast.expr, is_main: bool) -> Optional[bool]:
    """The value of a condition that is known before the program runs."""
    if isinstance(test, ast.Constant):
        return bool(test.value)
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return False
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return False
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = static_condition(test.operand, is_main)
        return None if inner is None else not inner
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        sides = [test.left, test.comparators[0]]
        names = [s.id for s in sides if isinstance(s, ast.Name)]
        texts = [s.value for s in sides if isinstance(s, ast.Constant)]
        if names == ["__name__"] and texts == ["__main__"]:
            if isinstance(test.ops[0], (ast.Eq, ast.Is)):
                return is_main
            if isinstance(test.ops[0], (ast.NotEq, ast.IsNot)):
                return not is_main
    return None


def _mentions_type_checking(test: ast.expr) -> bool:
    return any(isinstance(n, (ast.Name, ast.Attribute))
               and (getattr(n, "id", None) or getattr(n, "attr", None)) == "TYPE_CHECKING"
               for n in ast.walk(test))


def child_statements(node: ast.AST) -> Iterator[ast.AST]:
    """Children of ``node`` without the branches of an `if` that never run."""
    if isinstance(node, ast.If) and getattr(node, "const", None) is not None:
        yield node.test
        yield from node.body if node.const else node.orelse     # type: ignore[attr-defined]
        return
    yield from ast.iter_child_nodes(node)


class Loader:
    def __init__(self, main_path: str, registry: StubRegistry):
        self.registry = registry
        self.main_path = Path(main_path)
        self.root = self.main_path.resolve().parent
        self.modules: dict[str, ModuleInfo] = {}
        self.order: list[ModuleInfo] = []
        self.stub_modules: set[str] = set()
        self.site = site_folders()
        self.installed: Optional[dict[str, ast.Module]] = None  # the needed parts, by module
        self.bytes_io_class = False
        self.switches: list[tuple[str, ast.AST, str]] = []      # see closing_finalizers()
        self.bytes_io_check: Optional[tuple[ast.AST, str]] = None

    def load(self) -> ModuleInfo:
        main = self._read(self.main_path.stem, self.main_path, is_main=True)
        self._imports(main)
        self.order.append(main)
        return main

    # -- reading files -------------------------------------------------------
    def _read(self, name: str, path: Path, is_main: bool = False,
              is_package: bool = False) -> ModuleInfo:
        try:
            source = path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            raise TranslateError("file not found", path=str(path)) from None
        except UnicodeDecodeError as exc:
            raise TranslateError(f"not valid UTF-8: {exc}", path=str(path)) from None
        except OSError as exc:
            raise TranslateError(str(exc), path=str(path)) from None
        try:
            tree = ast.parse(source, str(path))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(source, str(path), "exec", dont_inherit=True)   # `return` outside a
                                                      # function and the like; nothing runs
        except SyntaxError as exc:
            at = ast.Pass(lineno=exc.lineno or 1, col_offset=max((exc.offset or 1) - 1, 0))
            raise TranslateError(f"invalid Python: {exc.msg}", at, str(path)) from None
        except ValueError as exc:
            raise TranslateError(f"invalid Python: {exc}", path=str(path)) from None
        namespace = "::".join(namespace_ident(re.sub(r"^(?=\d)|\W", "_", part)) for part in name.split("."))
        module = ModuleInfo(name, str(path), tree, namespace, is_main=is_main,
                            source=source, is_package=is_package)
        module.submodules = {}                               # type: ignore[attr-defined]
        if self._is_installed(path):
            tree = module.tree = self._needed_part(name, path)
        else:
            self._settle_optional_imports(tree)
        plainer(tree, name)
        list_tests(tree)
        rewrite_async(tree, name)
        plain_new_types(tree)
        plain_tuple_classes(tree)
        plain_str_classes(tree)
        spell_out_vars(tree)
        listed_variables(tree)
        self._bytes_io(tree, str(path))
        not_frozen(tree)
        pattern_methods(tree)
        method_aliases(tree)
        usual_not_equal(tree)
        hashed_class(tree)
        class_asserts(tree)
        add_mixins(tree)
        _mark_conditions(tree, is_main)
        return module

    # -- installed packages --------------------------------------------------
    def _is_installed(self, path: Path) -> bool:
        """Not for a program that is in such a folder itself.  A .venv in the program's folder is fine."""
        return STANDARD in path.parents and path.relative_to(STANDARD).parts[0] != "site-packages" or \
            any(f in path.parents and f != self.root and f not in self.root.parents for f in self.site)

    def _package_tree(self, path: Path) -> ast.Module:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), str(path))
        drop_dead_branches(tree, lambda t: package_condition(t, lambda x: static_condition(x, False)))
        folder = next(".".join(path.parent.relative_to(f).parts) for f in (*self.site, STANDARD)
                      if f in path.parents)
        for node in ast.walk(tree):                          # `from ._speedups import x`, in C or left out
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module \
                    and self._find(f"{folder}.{node.module}") is None:
                node.level, node.module = 0, f"{folder}.{node.module}"
        self._settle_optional_imports(tree)
        plain_new_types(tree)
        deleted_imports(tree)
        spell_out_vars(tree)
        python_2_names(tree)
        listed_variables(tree)
        main_module(tree)
        not_frozen(tree)
        self.switches += [(*found, str(path)) for found in closing_finalizers(tree)]
        calling_file(tree)
        separate_imports(tree)
        split_imports(tree)
        fail_missing_imports(tree, lambda n, tried: self._find(n) is None
                             and n.split(".")[0] not in sys.stdlib_module_names
                             and self.registry.module(n) is None and (tried or not is_compiled(n, self.site)))
        return tree

    def _needed_part(self, name: str, path: Path) -> ast.Module:
        if self.installed is None:
            self.installed = self._select()
        if name not in self.installed:                       # reached in a way _select() did not see
            self.installed[name] = self._package_tree(path)
        return self.installed[name]

    def _select(self) -> dict[str, ast.Module]:
        """Which parts of which installed modules the program needs, see packages.py."""
        trees: dict[str, ast.Module] = {}
        kinds: dict[str, Optional[str]] = {}

        def find(name: str) -> Optional[str]:
            if name not in kinds:
                found = self._find(name)
                kinds[name] = None
                if found is not None and found[0].is_file():
                    path = found[0]
                    if self._is_installed(path):
                        kinds[name], trees[name] = "package", self._package_tree(path)
                    elif LIBRARY not in path.parents:
                        kinds[name], trees[name] = "program", ast.parse(path.read_text(encoding="utf-8-sig"))
                        self._settle_optional_imports(trees[name])
            return kinds[name]

        def resolve(node: ast.ImportFrom, inside: str) -> str:
            package = inside.split(".") if node.level else []
            if node.level:
                found = self._find(inside)
                package = package[:len(package) - node.level + (1 if found and found[1] else 0)]
            return ".".join(package + ([node.module] if node.module else []))

        needed = Needed(resolve, find, trees.__getitem__, lambda n: n.split(".")[0] in sys.stdlib_module_names and n not in FROM_PYTHON)
        main = ast.parse(self.main_path.read_text(encoding="utf-8-sig"))
        self._settle_optional_imports(main)
        needed.program(main, "")
        needed.settle()
        for name, tree in trees.items():
            if kinds[name] == "package":
                needed.prune(name, tree)
        for name, tree in trees.items():
            if kinds[name] == "package":
                self._calling_files(name, tree, {"": main, **trees})
        for attribute, node, path in self.switches:
            if any(turned_on(tree, attribute) for tree in (main, *trees.values())):
                raise TranslateError(f"__del__ is not supported when '{attribute}' is set: finalizers are not "
                                     "supported", node, path)
        return trees

    def _calling_files(self, name: str, tree: ast.Module, trees: dict[str, ast.Module]) -> None:
        """A package that looks for the folder of the file that calls it."""
        for node in callers(tree):
            package = name.split(".")[0]
            files = [self.main_path if not other else self._find(other)[0]           # type: ignore[index]
                     for other, t in trees.items()
                     if other.split(".")[0] != package and imports_package(t, package)]
            files = [Path(os.path.abspath(f)) for f in files]
            if len({f.parent for f in files}) != 1:
                raise TranslateError(f"'{package}' looks for the folder of the file that calls it, and files in "
                                     "more than one folder import it", node, str(self._find(name)[0]),  # type: ignore
                                     hint="import it from one folder only, or pass the path yourself")
            node.value = str(files[0])

    def _bytes_io(self, tree: ast.Module, path: str) -> None:
        check, made = bytes_io_check(tree), bytes_io_classes(tree)
        if check is not None:
            self.bytes_io_check = (check, path)
        self.bytes_io_class = self.bytes_io_class or made is not None
        if self.bytes_io_class and self.bytes_io_check is not None:
            raise TranslateError("isinstance() with BytesIO is not supported in a program with a class based on "
                                 "BytesIO", *self.bytes_io_check)

    def _settle_optional_imports(self, tree: ast.Module) -> None:
        """`try: import x` / `except ImportError: ...`: decide now which one happens."""
        for node in ast.walk(tree):
            for field in ("body", "orelse", "finalbody"):
                body = getattr(node, field, None)
                if not isinstance(body, list):
                    continue
                for i in range(len(body) - 1, -1, -1):
                    if _is_optional_import(body[i]):
                        body[i:i + 1] = self._chosen_branch(body[i])

    def _chosen_branch(self, node: ast.Try) -> list[ast.stmt]:
        for stmt in node.body:
            names = [a.name for a in stmt.names] if isinstance(stmt, ast.Import) else \
                [stmt.module or ""] if stmt.level == 0 else []   # type: ignore[attr-defined]
            for name in names:
                if self._find(name) is None and self.registry.module(name) is None:
                    return node.handlers[0].body + node.finalbody
        return node.body + node.orelse + node.finalbody

    def _find(self, name: str) -> Optional[tuple[Path, bool]]:
        base = self.root.joinpath(*name.split("."))
        if (base / "__init__.py").is_file():
            return base / "__init__.py", True
        if base.with_name(base.name + ".py").is_file():
            return base.with_name(base.name + ".py"), False
        if base.is_dir() and any(base.glob("*.py")):
            return base, True                                # namespace package
        own = LIBRARY.joinpath(*name.split("."))
        if (own / "__init__.py").is_file():
            return own / "__init__.py", True
        if own.with_name(own.name + ".py").is_file():
            return own.with_name(own.name + ".py"), False
        top = name.split(".")[0]
        if name in FROM_PYTHON and (STANDARD / f"{name.replace('.', '/')}.py").is_file():
            return STANDARD / f"{name.replace('.', '/')}.py", False
        if top in sys.stdlib_module_names or top in C_EXTENSIONS or self.registry.module(top) is not None:
            return None
        return find_installed(name, self.site)

    def _user_module(self, name: str) -> Optional[ModuleInfo]:
        """Load module ``name`` (its parents must be loaded already)."""
        if name in self.modules:
            return self.modules[name]
        if name.split(".")[0] in _NEVER_SHADOWED:
            return None
        found = self._find(name)
        if found is None:
            return None
        path, is_package = found
        if path.resolve() == self.main_path.resolve():
            raise TranslateError("a module imports the main script; Python would run it twice",
                                 path=str(path))
        if path.is_dir():
            module = ModuleInfo(name, str(path), ast.Module([], []),
                                "::".join(map(namespace_ident, name.split("."))), is_package=True)
            module.submodules = {}                           # type: ignore[attr-defined]
        else:
            module = self._read(name, path, is_package=is_package)
        self.modules[name] = module
        parent, _, last = name.rpartition(".")
        if parent in self.modules:
            self.modules[parent].submodules[last] = module   # type: ignore[attr-defined]
        elif parent:                                         # pygame.sprite: Python in a C++ package
            stub = self.registry.module(parent)
            stub.__dict__.setdefault("submodules", {})[last] = module
        self._imports(module)
        self.order.append(module)
        return module

    # -- import statements ---------------------------------------------------
    def _imports(self, module: ModuleInfo) -> None:
        todo: list[tuple[ast.AST, bool]] = [(module.tree, False)]
        while todo:
            node, type_only = todo.pop(0)
            if isinstance(node, ast.If) and _mentions_type_checking(node.test):
                dead = node.orelse if node.const else node.body   # type: ignore[attr-defined]
                todo = [(n, True) for n in dead] + todo
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                node.type_only = type_only                   # type: ignore[attr-defined]
                node.init_modules = []                       # type: ignore[attr-defined]
                if isinstance(node, ast.Import):
                    self._import(node, module, type_only)
                else:
                    self._import_from(node, module, type_only)
                if not type_only:
                    for m in node.init_modules:              # type: ignore[attr-defined]
                        if m not in module.imports:
                            module.imports.append(m)
            else:
                todo = [(n, type_only) for n in child_statements(node)] + todo

    def _resolve(self, name: str, node: ast.AST, module: ModuleInfo,
                 inits: list[ModuleInfo]) -> AnyModule:
        """The module ``name``, loading its parent packages first."""
        parts = name.split(".")
        found: Optional[ModuleInfo] = None
        for i in range(len(parts)):
            prefix = ".".join(parts[: i + 1])
            found = self._user_module(prefix)
            if found is None:
                break
            inits.append(found)
        if found is None and not inits and len(parts) > 1 and self.registry.module(parts[0]):
            found = self._user_module(name)                  # pygame.sprite
            if found is not None:
                inits.append(found)
        if found is not None:
            return found
        stub = None if inits else self.registry.module(name)
        if stub is not None:
            if self.registry.has_runtime(name):
                self.stub_modules.add(name)
            return stub
        raise self._missing(name, node, module)

    def _missing(self, name: str, node: ast.AST, module: ModuleInfo) -> TranslateError:
        top = name.split(".")[0]
        if top != name and self.registry.module(top) is not None:
            text = f"module '{name}' is not supported by the C++ runtime"
            hint = f"see the README for the parts of '{top}' that are"
        elif top in C_EXTENSIONS:
            text = (f"module '{name}' is built on compiled C/C++/Fortran extensions, "
                    "which cannot be translated from Python source")
            hint = "only pure Python modules can be translated"
        elif is_compiled(name, self.site):
            text = f"module '{name}' is written in C, which cannot be translated from Python source"
            hint = "only the Python modules of installed packages are translated"
        elif top in sys.stdlib_module_names:
            text = f"standard library module '{name}' is not supported by the C++ runtime"
            known = [p.stem for p in self.registry.directory.glob("*.pyi")]
            known += [".".join(p.relative_to(LIBRARY).with_suffix("").parts) for p in LIBRARY.rglob("*.py")
                      if p.name != "__init__.py"]
            hint = "supported: " + ", ".join(sorted(n for n in known if n != "builtins" and n[0] != "_"))
        else:
            text = f"no module named '{name}'"
            hint = f"looked in {', '.join(map(str, [self.root, *self.site]))}"
        return TranslateError(text, node, module.path, hint)

    def _import(self, node: ast.Import, module: ModuleInfo, type_only: bool) -> None:
        bindings: list[tuple[str, AnyModule]] = []
        for alias in node.names:
            inits: list[ModuleInfo] = []
            try:
                target = self._resolve(alias.name, node, module, inits)
            except TranslateError:
                if type_only:
                    continue
                raise
            node.init_modules += inits                       # type: ignore[attr-defined]
            if isinstance(target, StubModule):
                node.init_modules += self._python_parts(alias.asname or alias.name, target, module)
                self.stub_modules |= self._numpy_parts(alias.asname or alias.name, target, module)
            if alias.asname:
                bindings.append((alias.asname, target))
            else:
                bindings.append((alias.name.split(".")[0], self._top(alias.name, target)))
        node.bindings = bindings                             # type: ignore[attr-defined]

    def _python_parts(self, name: str, stub: StubModule, module: ModuleInfo) -> list[ModuleInfo]:
        """`import pygame` makes pygame.sprite reachable, which is written in Python."""
        folder = LIBRARY.joinpath(*stub.name.split("."))
        if not folder.is_dir():
            return []
        used = {n.attr for n in ast.walk(module.tree) if isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name) and n.value.id == name}
        found = [self._user_module(f"{stub.name}.{p.stem}") for p in sorted(folder.glob("*.py")) if p.stem in used]
        return [m for m in found if m is not None]

    def _numpy_parts(self, name: str, stub: StubModule, module: ModuleInfo) -> set[str]:
        """`import numpy as np` makes np.random reachable; it has a header of its own."""
        if stub.name != "numpy":
            return set()
        self._numpy_rewrites(name, module.tree)
        for n in ast.walk(module.tree):                      # np.add.at(...) is np.add_at(...) in the stub
            inner = n.value if isinstance(n, ast.Attribute) else None
            if isinstance(inner, ast.Attribute) and isinstance(inner.value, ast.Name) and inner.value.id == name \
                    and n.attr in ("at", "outer", "reduce", "accumulate", "reduceat") and f"{inner.attr}_{n.attr}" in stub.functions:
                n.attr, n.value = f"{inner.attr}_{n.attr}", inner.value
        used = {n.attr for n in ast.walk(module.tree) if isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name) and n.value.id == name}
        return {f"numpy.{part}" for part in used & {"linalg", "random"}}

    @staticmethod
    def _numpy_rewrites(name: str, tree: ast.Module) -> None:
        """Calls whose result has a type that only the text around them tells."""
        def function(node: ast.AST, attr: str) -> bool:
            return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == attr \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == name

        def ending(node: Optional[ast.expr]) -> str:         # of a file name, as far as the text shows it
            if isinstance(node, ast.BinOp):
                return ending(node.right)
            if isinstance(node, ast.JoinedStr):
                return ending(node.values[-1]) if node.values else ""
            if isinstance(node, ast.Call) and node.args and not node.keywords:      # Path(...), os.path.join(...)
                return ending(node.args[-1])
            return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""

        zipped = any(isinstance(n, ast.Attribute) and n.attr in ("savez", "savez_compressed", "NpzFile")
                     or isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.endswith(".npz")
                     for n in ast.walk(tree))
        for n in ast.walk(tree):
            several: Optional[ast.expr] = None               # gy, gx = np.gradient(a)
            if isinstance(n, ast.Assign) and all(isinstance(t, (ast.Tuple, ast.List)) for t in n.targets):
                several = n.value
            elif isinstance(n, ast.Starred):
                several = n.value
            if several is not None and function(several, "gradient"):
                several.func.attr = "gradient_all"           # type: ignore[attr-defined]
            if function(n, "load") and zipped:
                assert isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                end = ending(n.args[0]) if n.args else ""
                if not end.endswith(".npy"):
                    n.func.attr = "load_npz" if end.endswith(".npz") else "load_any"
            if isinstance(n, ast.Attribute):                 # np.lib.stride_tricks.x is np.x in the stub
                inner = n.value
                if isinstance(inner, ast.Attribute) and inner.attr == "stride_tricks":
                    inner = inner.value
                if isinstance(inner, ast.Attribute) and inner.attr == "lib" and isinstance(inner.value, ast.Name) \
                        and inner.value.id == name and n.attr == "sliding_window_view":
                    n.value = inner.value

    def _top(self, name: str, target: AnyModule) -> AnyModule:
        """`import a.b` binds `a`, through which `a.b` is reachable."""
        parts = name.split(".")
        if len(parts) == 1:
            return target
        if isinstance(target, ModuleInfo):
            return self.modules[parts[0]]
        top = self.registry.module(parts[0])
        if top is None:
            top = StubModule(parts[0])
            self.registry._modules[parts[0]] = top
        holder = top
        holder.__dict__.setdefault("submodules", {})[parts[1]] = target
        return top

    def _import_from(self, node: ast.ImportFrom, module: ModuleInfo, type_only: bool) -> None:
        inits: list[ModuleInfo] = []
        node.submodules = {}                                 # type: ignore[attr-defined]
        node.module_obj = None                               # type: ignore[attr-defined]
        name = self._absolute(node, module)
        try:
            target = self._resolve(name, node, module, inits)
        except TranslateError:
            if type_only:
                return
            raise
        node.module_obj = target                             # type: ignore[attr-defined]
        for alias in node.names:
            if isinstance(target, ModuleInfo) and target.is_package and alias.name != "*":
                if _binds(target.tree, alias.name):
                    continue
                sub = self._user_module(f"{name}.{alias.name}")
                if sub is not None:
                    node.submodules[alias.name] = sub        # type: ignore[attr-defined]
                    inits.append(sub)
            elif isinstance(target, StubModule):
                sub_stub = self.registry.module(f"{name}.{alias.name}")
                if sub_stub is not None:
                    node.submodules[alias.name] = sub_stub   # type: ignore[attr-defined]
                    self.stub_modules.add(sub_stub.name)
                elif (LIBRARY.joinpath(*name.split(".")) / f"{alias.name}.py").is_file():
                    sub = self._user_module(f"{name}.{alias.name}")
                    if sub is not None:
                        node.submodules[alias.name] = sub    # type: ignore[attr-defined]
                        inits.append(sub)
        node.init_modules = inits                            # type: ignore[attr-defined]

    def _absolute(self, node: ast.ImportFrom, module: ModuleInfo) -> str:
        if not node.level:
            return node.module or ""
        if module.is_main:
            raise TranslateError("relative import in the main script (Python rejects it too)",
                                 node, module.path)
        package = module.name.split(".")
        if not module.is_package:
            package = package[:-1]
        if node.level - 1 >= len(package):
            raise TranslateError("relative import goes above the top package", node, module.path)
        package = package[: len(package) - (node.level - 1)]
        return ".".join(package + ([node.module] if node.module else []))


def _is_optional_import(node: ast.AST) -> bool:
    if not isinstance(node, ast.Try) or len(node.handlers) != 1 or node.handlers[0].name:
        return False
    caught = node.handlers[0].type
    return (all(isinstance(s, (ast.Import, ast.ImportFrom)) for s in node.body)
            and (caught is None or (isinstance(caught, ast.Name) and caught.id in
                                    ("ImportError", "ModuleNotFoundError", "Exception"))))


def _binds(tree: ast.Module, name: str) -> bool:
    """Does the top level of a package define ``name`` itself (not as a submodule)?"""
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.ClassDef)) and stmt.name == name:
            return True
        if isinstance(stmt, ast.ImportFrom):
            relative_self = stmt.level == 1 and not stmt.module
            if not relative_self and any((a.asname or a.name) == name for a in stmt.names):
                return True
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return True
    return False


def _mark_conditions(tree: ast.Module, is_main: bool) -> None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp, ast.While)):
            node.const = static_condition(node.test, is_main)   # type: ignore[attr-defined]
