"""Installed pure Python packages: where they are, and which parts of them a program needs.

A package is translated like the program's own modules, but only what the program can reach.
One unsupported function that nobody calls would otherwise make the whole package useless.

Functions, classes and variables are followed from the program through the imports.  Which class
an attribute belongs to is not known yet, so a method of a class in use stays when anything in
use mentions its name.  A name computed at run time, `getattr(self, "visit_" + x)`, keeps the
methods that begin like it, and all methods if its beginning is unknown.  Code of the program
itself is never left out.
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from typing import Callable, Iterator, Optional

_PLAIN_DECORATORS = {"property", "staticmethod", "classmethod", "overload", "lru_cache", "cache",
                     "cached_property", "dataclass", "total_ordering", "wraps", "contextmanager",
                     "abstractmethod", "final", "setter", "getter", "deleter", "runtime_checkable",
                     "unique", "override"}
_PLAIN_BASES = {"object", "ABC", "Protocol", "Generic", "NamedTuple", "Enum", "IntEnum", "Exception",
                "ValueError", "TypeError", "KeyError", "RuntimeError", "LookupError"}
# Methods the runtime calls by itself.
_CALLED_BY_OTHERS = {"read", "readline", "readinto", "write", "close", "flush", "seek", "tell", "keys",
                     "send", "throw", "register", "_missing_", "_generate_next_value_"}
_PLAIN_CALLS = {"compile", "TypeVar", "ParamSpec", "namedtuple", "getLogger", "frozenset", "set", "dict",
                "tuple", "list", "object", "NewType"}


def site_folders() -> list[Path]:
    """The folders of installed packages: of the active virtual environment, then of this Python."""
    found: list[Path] = []
    env = os.environ.get("VIRTUAL_ENV")
    if env:
        found += sorted(Path(env).glob("lib/python3*/site-packages"))
    found += [Path(p) for p in sys.path if Path(p).name in ("site-packages", "dist-packages")]
    return [p for p in dict.fromkeys(found) if p.is_dir()]


def find_installed(name: str, folders: list[Path]) -> Optional[tuple[Path, bool]]:
    for folder in folders:
        base = folder.joinpath(*name.split("."))
        if (base / "__init__.py").is_file():
            return base / "__init__.py", True
        single = base.with_name(base.name + ".py")
        if single.is_file():
            return single, False
    return None


def is_compiled(name: str, folders: list[Path]) -> bool:
    """Is the module an extension written in C?"""
    return any(any(base.parent.glob(f"{base.name}.*.so")) or base.with_name(base.name + ".so").is_file()
               for base in (f.joinpath(*name.split(".")) for f in folders))


def package_condition(test: ast.expr, plain: Callable[[ast.expr], Optional[bool]]) -> Optional[bool]:
    """Also decides sys.version_info, sys.platform and os.name: packages choose imports by them."""
    if isinstance(test, ast.BoolOp):
        values = [package_condition(v, plain) for v in test.values]
        stop = isinstance(test.op, ast.Or)
        for value in values:
            if value is stop:
                return stop
            if value is None:
                return None
        return not stop
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = package_condition(test.operand, plain)
        return None if inner is None else not inner
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        left, op, right = test.left, test.ops[0], test.comparators[0]
        value: object = None
        index = None
        if isinstance(left, ast.Subscript):
            left, index = left.value, left.slice
        if isinstance(left, ast.Attribute) and isinstance(left.value, ast.Name):
            value = {("sys", "version_info"): tuple(sys.version_info[:3]), ("sys", "platform"): sys.platform,
                     ("os", "name"): os.name}.get((left.value.id, left.attr))
        try:
            other = ast.literal_eval(right)
            if index is not None and value is not None:
                if isinstance(index, ast.Slice):
                    ends = [None if e is None else ast.literal_eval(e) for e in (index.lower, index.upper, index.step)]
                    value = value[slice(*ends)]              # type: ignore[index]
                else:
                    value = value[ast.literal_eval(index)]   # type: ignore[index]
            if value is not None:
                for kind, result in ((ast.Eq, lambda: value == other), (ast.NotEq, lambda: value != other),
                                     (ast.Lt, lambda: value < other), (ast.LtE, lambda: value <= other),
                                     (ast.Gt, lambda: value > other), (ast.GtE, lambda: value >= other),
                                     (ast.In, lambda: value in other), (ast.NotIn, lambda: value not in other)):
                    if isinstance(op, kind):
                        return result()
        except (ValueError, TypeError, IndexError):
            pass
    return plain(test)


def drop_dead_branches(tree: ast.AST, decide: Callable[[ast.expr], Optional[bool]]) -> None:
    """Replace each `if` that is decided before the program runs by the branch that is taken."""
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            body = getattr(node, field, None)
            if not isinstance(body, list):
                continue
            i = 0
            while i < len(body):
                stmt = body[i]
                chosen = decide(stmt.test) if isinstance(stmt, ast.If) and not _type_checking(stmt.test) else None
                if chosen is None:
                    i += 1
                else:
                    body[i:i + 1] = stmt.body if chosen else stmt.orelse
            if not body and field == "body" and not isinstance(node, ast.Module):
                body.append(ast.Pass(lineno=getattr(node, "lineno", 1), col_offset=0,
                                     end_lineno=getattr(node, "lineno", 1), end_col_offset=0))


def _type_checking(test: ast.expr) -> bool:
    return any(getattr(n, "id", getattr(n, "attr", None)) == "TYPE_CHECKING" for n in ast.walk(test))


def _last_name(node: ast.expr) -> str:
    while isinstance(node, (ast.Call, ast.Subscript)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


class Needed:
    """What of the installed packages stays.  ``program`` for the program's own code, then ``settle``."""

    def __init__(self, resolve: Callable[[ast.stmt, str], str], find: Callable[[str], Optional[str]],
                 tree_of: Callable[[str], ast.Module], is_standard: Callable[[str], bool]) -> None:
        self.resolve = resolve                                # absolute name of `from x import`
        self.find = find                                      # "package", "program" or None; loads it
        self.tree_of = tree_of
        self.is_standard = is_standard
        self.wanted: set[tuple[str, str]] = set()             # (module, name at its top level)
        self.attributes: set[str] = set(_CALLED_BY_OTHERS)
        self.bound: dict[tuple[str, str], set[tuple[str, str]]] = {}    # import: (module, "") or (module, name)
        self.stars: dict[str, set[str]] = {}                  # module: those it takes `*` from
        self.any_name = False
        self.prefixes: set[str] = set()                       # getattr(self, "visit_" + x)
        self.waiting: list[tuple[ast.stmt, set[str], str, bool]] = []    # (statement, names, module, a method?)
        self.kept: set[int] = set()
        self.modules: set[str] = set()

    def program(self, tree: ast.AST, module: str) -> None:
        self._mention([tree], module)
        for node in self._live(tree):
            if isinstance(node, ast.ImportFrom):
                for a in node.names:
                    self._want(module, a.asname or a.name)

    def settle(self) -> None:
        changed = True
        while changed:
            changed = False
            waiting, self.waiting = self.waiting, []
            for item in waiting:
                stmt, names, module, method = item
                found = names & self.attributes if method else any((module, n) in self.wanted for n in names)
                if found or method and (self.any_name or any(n.startswith(p) for n in names for p in self.prefixes)):
                    self._keep(stmt, module)
                    changed = True
                else:
                    self.waiting.append(item)

    def prune(self, name: str, tree: ast.Module) -> None:
        """Take out what does not stay."""
        for node in [tree, *(n for n in tree.body if isinstance(n, ast.ClassDef))]:
            body = []
            for stmt in node.body:
                if isinstance(stmt, ast.ImportFrom) and stmt.module != "__future__" \
                        and stmt.names[0].name != "*" and node is tree:
                    stmt.names = [a for a in stmt.names if (name, a.asname or a.name) in self.wanted]
                    if not stmt.names and not stmt.level and self.is_standard(stmt.module or ""):
                        continue
                elif id(stmt) not in self.kept:
                    continue
                body.append(stmt)
            if not body and node is not tree:
                body = [ast.copy_location(ast.Pass(), node)]
            node.body = body

    # -- names -------------------------------------------------------------------
    def _want(self, module: str, name: str) -> None:
        if (module, name) in self.wanted:
            return
        self.wanted.add((module, name))
        for target, other in self.bound.get((module, name), ()):
            if other:
                self._want(target, other)
        for target in self.stars.get(module, ()):
            self._want(target, name)

    def _bind(self, module: str, name: str, target: str, other: str) -> None:
        self.bound.setdefault((module, name), set()).add((target, other))
        if other and (module, name) in self.wanted:
            self._want(target, other)

    def _modules_of(self, node: ast.expr, module: str) -> set[str]:
        """The modules an expression can stand for."""
        if isinstance(node, ast.Name):
            found: set[str] = set()
            todo, seen = [(module, node.id)], set()
            while todo:
                key = todo.pop()
                if key in seen:
                    continue
                seen.add(key)
                for target, other in self.bound.get(key, ()):
                    if not other:
                        found.add(target)
                    elif f"{target}.{other}" in self.modules:
                        found.add(f"{target}.{other}")
                    else:
                        todo.append((target, other))
            return found
        if isinstance(node, ast.Attribute):
            return {f"{m}.{node.attr}" for m in self._modules_of(node.value, module) if f"{m}.{node.attr}" in self.modules}
        return set()

    # -- the walk ----------------------------------------------------------------
    def _module(self, name: str) -> None:
        if name in self.modules:
            return
        self.modules.add(name)
        kind = self.find(name)
        if kind == "program":
            self.program(self.tree_of(name), name)
        elif kind == "package":
            for stmt in self.tree_of(name).body:
                self._offer(stmt, name)

    def _import(self, node: ast.stmt, module: str) -> None:
        if isinstance(node, ast.Import):
            for a in node.names:
                parts = a.name.split(".")
                for i in range(len(parts)):
                    self._parent(".".join(parts[:i + 1]))
                self._bind(module, a.asname or parts[0], a.name if a.asname else parts[0], "")
            return
        assert isinstance(node, ast.ImportFrom)
        base = self.resolve(node, module)
        parts = base.split(".")
        for i in range(len(parts)):
            self._parent(".".join(parts[:i + 1]))
        for a in node.names:
            if a.name == "*":
                self.stars.setdefault(module, set()).add(base)
                for m, n in list(self.wanted):
                    if m == module:
                        self._want(base, n)
                continue
            if self.find(f"{base}.{a.name}"):
                self._module(f"{base}.{a.name}")
            self._bind(module, a.asname or a.name, base, a.name)

    def _parent(self, name: str) -> None:
        if self.find(name):
            self._module(name)

    def _offer(self, stmt: ast.stmt, module: str) -> None:
        """A statement at the top of a module: it stays now, or when somebody names it."""
        names = self._optional(stmt)
        if names is None:
            self._keep(stmt, module)
        else:
            self.waiting.append((stmt, names, module, False))

    def _optional(self, stmt: ast.stmt) -> Optional[set[str]]:
        """The names a statement defines, if leaving it out changes nothing else."""
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            plain = all(_last_name(d) in _PLAIN_DECORATORS or self._only_wraps(d) for d in stmt.decorator_list)
            return {stmt.name} if plain else None
        if isinstance(stmt, ast.Import) and all(self.is_standard(a.name) for a in stmt.names):
            if len(stmt.names) == 1:
                return {(a.asname or a.name).split(".")[0] for a in stmt.names}
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if not all(isinstance(t, ast.Name) for t in targets):
                return None
            names = {t.id for t in targets}                   # type: ignore[attr-defined]
            harmless = names == {"__all__"} or stmt.value is None or all(
                not isinstance(n, (ast.Call, ast.NamedExpr, ast.Await)) or
                isinstance(n, ast.Call) and (_last_name(n.func) in _PLAIN_CALLS or self._only_wraps(n))
                for n in ast.walk(stmt.value))
            return names if harmless else None
        return None

    def _only_wraps(self, call: ast.expr) -> bool:
        """A call of a package's function that only defines functions and returns one: nothing happens yet."""
        func = call.func if isinstance(call, ast.Call) else call
        if not isinstance(func, ast.Name):
            return False
        found = [s for m in self.modules if self.find(m) == "package" for s in self.tree_of(m).body
                 if isinstance(s, (ast.FunctionDef, ast.ClassDef)) and s.name == func.id]
        return len(found) == 1 and isinstance(found[0], ast.FunctionDef) and all(
            isinstance(s, ast.FunctionDef) and all(_last_name(d) in ("property", "setter", "wraps")
                                                   for d in s.decorator_list)
            or isinstance(s, ast.Return) and isinstance(s.value, ast.Name)
            or isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) for s in found[0].body)

    def _keep(self, stmt: ast.stmt, module: str) -> None:
        self.kept.add(id(stmt))
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and self._optional(stmt) == {"__all__"}:
            return
        if not isinstance(stmt, ast.ClassDef):
            self._mention([stmt], module)
            return
        self._mention([*stmt.decorator_list, *stmt.bases, *stmt.keywords], module)
        closed = all(_last_name(b) in _PLAIN_BASES or self._from_package(b) for b in stmt.bases)
        for part in stmt.body:
            method = isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef))
            alias = isinstance(part, ast.Assign) and isinstance(part.value, ast.Call) and self._only_wraps(part.value)
            names = self._optional(part) if closed and (method or alias) else None
            if names is None or next(iter(names)).startswith("__"):
                self.kept.add(id(part))
                self._mention([part], module)
                if not method:                                # `size = property(_get_size)`
                    self.attributes |= {n.id for n in ast.walk(part) if isinstance(n, ast.Name)}
            else:
                self.waiting.append((part, names, module, True))

    def _from_package(self, base: ast.expr) -> bool:
        name = _last_name(base)
        return any(isinstance(s, ast.ClassDef) and s.name == name
                   for m in self.modules if self.find(m) == "package" for s in self.tree_of(m).body)

    def _mention(self, nodes: list[ast.AST], module: str) -> None:
        found = [n for root in nodes for n in self._live(root)]
        for node in found:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self._import(node, module)
                if node not in nodes and isinstance(node, ast.ImportFrom):       # prune() keeps all of it
                    for a in node.names:
                        self._want(module, a.asname or a.name)
        own = {n.id for n in found if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        listed: dict[str, set[str]] = {}                      # for name in ("hidden", "size"): getattr(x, name)
        for node in found:
            if isinstance(node, ast.For) and isinstance(node.target, ast.Name) \
                    and isinstance(node.iter, (ast.Tuple, ast.List)) \
                    and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.iter.elts):
                listed.setdefault(node.target.id, set()).update(e.value for e in node.iter.elts)   # type: ignore
        for name in list(listed):
            if sum(isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store) for n in found) != sum(
                    isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == name for n in found):
                del listed[name]
        for node in found:
            if isinstance(node, ast.Name):
                self._want(module, node.id)
                if node.id in ("globals", "dir") and node.id not in own:
                    self.any_name = True
            elif isinstance(node, ast.Attribute):
                self.attributes.add(node.attr)
                for m in self._modules_of(node.value, module):
                    self._want(m, node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 200:
                for word in "".join(c if c.isalnum() or c == "_" else " " for c in node.value).split():
                    self._want(module, word)                  # "Optional[Tag]"
                    if word == node.value:
                        self.attributes.add(word)
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("getattr", "hasattr") \
                    and len(node.args) > 1 and not isinstance(node.args[1], ast.Constant):
                start = _constant_start(node.args[1])
                if isinstance(node.args[1], ast.Name) and node.args[1].id in listed:
                    self.attributes |= listed[node.args[1].id]
                elif start:
                    self.prefixes.add(start)
                else:
                    self.any_name = True

    @staticmethod
    def _live(root: ast.AST) -> Iterator[ast.AST]:
        """All nodes without docstrings and `if TYPE_CHECKING:`."""
        todo = [root]
        while todo:
            node = todo.pop()
            yield node
            if isinstance(node, ast.If) and _type_checking(node.test):
                todo += node.orelse
            elif not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
                todo += ast.iter_child_nodes(node)


def _constant_start(name: ast.expr) -> str:
    """What a computed name begins with: "visit_" of "visit_" + x, f"visit_{x}" and "visit_%s" % x."""
    if isinstance(name, ast.BinOp) and isinstance(name.op, ast.Add):
        return _constant_start(name.left) or (name.left.value if isinstance(name.left, ast.Constant)
                                              and isinstance(name.left.value, str) else "")
    if isinstance(name, ast.JoinedStr) and name.values and isinstance(name.values[0], ast.Constant):
        return str(name.values[0].value)
    if isinstance(name, ast.BinOp) and isinstance(name.op, ast.Mod) and isinstance(name.left, ast.Constant):
        return str(name.left.value).split("%")[0]
    return ""


def split_imports(tree: ast.Module) -> None:
    """`import a, b` as two statements, so that each can go by itself."""
    tree.body = [part for stmt in tree.body for part in (
        [ast.copy_location(ast.Import([a]), stmt) for a in stmt.names] if isinstance(stmt, ast.Import) else [stmt])]


def fail_missing_imports(tree: ast.Module, missing: Callable[[str, bool], bool]) -> None:
    """Importing a package that is not installed raises when it runs, as in Python.  Directly at the
    top of a module it stays: that is an error in any case.  In a `try` that goes for modules in
    C, too: packages have a slower way in Python for computers without them."""
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            body = getattr(node, field, None)
            if not isinstance(body, list) or node is tree or isinstance(node, ast.If) and _type_checking(node.test):
                continue
            for i, stmt in enumerate(body):
                names = [a.name for a in stmt.names] if isinstance(stmt, ast.Import) else \
                    [stmt.module or ""] if isinstance(stmt, ast.ImportFrom) and not stmt.level else []
                parts = [n.split(".") for n in names]
                name = next((whole for p in parts for whole in (".".join(p[:i + 1]) for i in range(len(p)))
                             if missing(whole, isinstance(node, ast.Try))), None)
                if name is not None:
                    new = ast.parse(f"raise ModuleNotFoundError({f'No module named {name!r}'!r})").body[0]
                    for part in ast.walk(new):
                        if hasattr(part, "lineno"):
                            ast.copy_location(part, stmt)
                    body[i:] = [new]
                    break


def plain_new_types(tree: ast.Module) -> None:
    """`Name = NewType("Name", str)`: another name of str, which is what Name(x) gives back.
    `from typing import Pattern`: the class is in `re`."""
    for stmt in list(tree.body):
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call) and len(stmt.value.args) == 2 \
                and _last_name(stmt.value.func) == "NewType":
            of = stmt.value.args[1]
            if isinstance(of, ast.Subscript) or isinstance(of, ast.Name) and of.id in ("str", "int", "float", "bytes"):
                stmt.value = of
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":      # the others are always on
            stmt.names = [a for a in stmt.names if a.name == "annotations"]
            if not stmt.names:
                tree.body.remove(stmt)
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "typing" and not stmt.level:
            regex = [a for a in stmt.names if a.name in ("Match", "Pattern")]
            if regex:
                stmt.names = [a for a in stmt.names if a not in regex]
                tree.body.insert(tree.body.index(stmt), ast.copy_location(ast.ImportFrom("re", regex, 0), stmt))
                if not stmt.names:
                    tree.body.remove(stmt)


def separate_imports(tree: ast.Module) -> None:
    """`if a: from m import x` / `else: x = f()` in a function: the import gets a name of its own."""
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef):
            continue
        assigned = {n.id for n in ast.walk(func) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        for node in ast.walk(func):
            for field in ("body", "orelse", "finalbody"):
                body = getattr(node, field, None)
                for stmt in list(body) if isinstance(body, list) else []:
                    for a in stmt.names if isinstance(stmt, ast.ImportFrom) else []:
                        name = a.asname or a.name
                        if name in assigned:
                            a.asname = f"imported_{name}"
                            new = ast.parse(f"{name} = imported_{name}").body[0]
                            for part in ast.walk(new):
                                if hasattr(part, "lineno"):
                                    ast.copy_location(part, stmt)
                            body.insert(body.index(stmt) + 1, new)


def spell_out_vars(tree: ast.Module) -> None:
    """`text % vars(Names)` with a class that only holds constants: a dict of them."""
    names: dict[str, list[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.bases and not node.keywords and not node.decorator_list:
            parts = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                                  or isinstance(s, ast.Pass))]
            if all(isinstance(s, ast.Assign) and all(isinstance(t, ast.Name) for t in s.targets) for s in parts):
                names[node.name] = [t.id for s in parts for t in s.targets]          # type: ignore[attr-defined]
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.right, ast.Call) \
                and isinstance(node.right.func, ast.Name) and node.right.func.id == "vars" \
                and len(node.right.args) == 1 and isinstance(node.right.args[0], ast.Name) \
                and node.right.args[0].id in names:
            cls = node.right.args[0].id
            new = ast.parse("{" + ", ".join(f"{n!r}: {cls}.{n}" for n in dict.fromkeys(names[cls])) + "}").body[0]
            for part in ast.walk(new):
                if hasattr(part, "lineno"):
                    ast.copy_location(part, node.right)
            node.right = new.value                           # type: ignore[attr-defined]
