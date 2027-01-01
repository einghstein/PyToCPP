"""Things Python has two ways to write, or that stand for something simpler: one way is left for the rest of the translator.

* `x.__class__` is `type(x)`.
* A `TypedDict` is a dict when the program runs: `class P(TypedDict): ...` becomes `P = dict`.
* `getattr(math, name)` calls a function that knows the members the program names in its strings.
* A few classes of modules that are C++ here are written in Python, in a module of their own (MOVED).
"""
from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

STUBS = Path(__file__).parent / "stubs"

# (module, name) -> the module in library/ that has it
MOVED = {("collections", n): "_collections_more" for n in ("ChainMap", "UserDict", "UserList")}


def plainer(tree: ast.Module, name: str) -> None:
    source = [n for n in ast.walk(tree)]
    bound = {n.id for n in source if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {
        n.name for n in source if isinstance(n, (ast.FunctionDef, ast.ClassDef))} | {n.arg for n in source if isinstance(n, ast.arg)}
    if any(isinstance(n, ast.Attribute) and n.attr == "__class__" and isinstance(n.ctx, ast.Load) for n in source) \
            and "type" not in bound:
        _Classes().visit(tree)
    if any(isinstance(n, ast.alias) and n.name == "TypedDict" or isinstance(n, ast.Attribute) and n.attr == "TypedDict"
           for n in source):
        _TypedDicts().visit(tree)
    if {"getattr", "hasattr"} & {n.id for n in source if isinstance(n, ast.Name)} - bound:
        _modules_by_name(tree, source, bound)
    if name not in MOVED.values():
        _move(tree, source)


def _modules_by_name(tree: ast.Module, nodes: list[ast.AST], bound: set[str]) -> None:
    modules = {a.asname or a.name: a.name for s in tree.body if isinstance(s, ast.Import) for a in s.names
               if "." not in a.name and a.name in sys.stdlib_module_names and (STUBS / f"{a.name}.pyi").exists()}
    modules = {shown: real for shown, real in modules.items() if shown not in bound}
    calls = [n for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords
             and n.func.id in ("getattr", "hasattr") and len(n.args) in (2, 3) and isinstance(n.args[0], ast.Name)
             and n.args[0].id in modules]
    if not calls:
        return
    strings = {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier()}
    helpers: dict[str, str] = {}
    for call in calls:
        shown = call.args[0].id                               # type: ignore[attr-defined]
        real = modules[shown]
        there = set(dir(importlib.import_module(real)))
        ours = _stub_names(real)
        word = call.args[1].value if isinstance(call.args[1], ast.Constant) else None
        if isinstance(word, str) and word in there and word not in ours:
            continue                                          # the usual message: it is not supported
        if call.func.id == "hasattr":                         # type: ignore[attr-defined]
            test: ast.expr = ast.Constant(word in there) if isinstance(word, str) else ast.Compare(
                call.args[1], [ast.In()], [ast.Set([ast.Constant(w) for w in sorted(there)])])
            _become(call, test)
        elif isinstance(word, str) and word in there:
            _become(call, ast.Attribute(call.args[0], word, ast.Load()))
        else:
            maker = f"_{shown}_by_name"
            lines = [f"def {maker}(name, *other):"]
            lines += [f"    if name == {w!r}: return {shown}.{w}" for w in sorted(strings & there & ours)]
            left = sorted(there - (strings & ours))
            lines += [f"    if name in {{{', '.join(map(repr, left))}}}:", "        raise NotImplementedError("
                      f"f\"PyToCPP: getattr({shown}, name) only knows names that are written as strings in the same file, not {{name!r}}\")",
                      "    if other: return other[0]",
                      f"    raise AttributeError(f\"module {real!r} has no attribute {{name!r}}\")"]
            helpers[maker] = "\n".join(lines)
            call.func = ast.copy_location(ast.Name(maker, ast.Load()), call)
            call.args = call.args[1:]
    last = max(i for i, s in enumerate(tree.body) if isinstance(s, ast.Import))
    for text in helpers.values():
        made = ast.parse(text).body[0]
        for n in ast.walk(made):
            if hasattr(n, "lineno"):
                ast.copy_location(n, tree.body[last])
        tree.body.insert(last + 1, made)


def _become(call: ast.Call, new: ast.expr) -> None:
    """The call node turns into another expression without its parent knowing."""
    ast.copy_location(new, call)
    ast.fix_missing_locations(new)
    call.__class__ = new.__class__                            # type: ignore[assignment]
    for field in ("func", "args", "keywords"):
        delattr(call, field)
    call.__dict__.update(new.__dict__)


def _stub_names(module: str) -> set[str]:
    found: set[str] = set()
    for s in ast.parse((STUBS / f"{module}.pyi").read_text(encoding="utf-8")).body:
        if isinstance(s, (ast.FunctionDef, ast.ClassDef)):
            found.add(s.name)
        elif isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
            found.add(s.target.id)
        elif isinstance(s, ast.Assign):
            found.update(t.id for t in s.targets if isinstance(t, ast.Name))
        elif isinstance(s, ast.ImportFrom):
            found.update(a.asname or a.name for a in s.names)
    return found


class _Classes(ast.NodeTransformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        if node.attr != "__class__" or not isinstance(node.ctx, ast.Load):
            return node
        return ast.copy_location(ast.Call(ast.copy_location(ast.Name("type", ast.Load()), node), [node.value], []), node)


class _TypedDicts(ast.NodeTransformer):
    def __init__(self) -> None:
        self.names = {"TypedDict"}

    def _is_typed(self, node: ast.expr) -> bool:
        return isinstance(node, ast.Name) and node.id in self.names or isinstance(node, ast.Attribute) and node.attr == "TypedDict"

    def _dict(self, name: str, at: ast.stmt) -> ast.stmt:
        self.names.add(name)
        new = ast.copy_location(ast.Assign([ast.Name(name, ast.Store())], ast.Name("dict", ast.Load())), at)
        return ast.fix_missing_locations(new)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        if node.bases and all(self._is_typed(b) for b in node.bases):
            return self._dict(node.name, node)
        return self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST:      # P = TypedDict("P", {...})
        if isinstance(node.value, ast.Call) and self._is_typed(node.value.func) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            return self._dict(node.targets[0].id, node)
        return self.generic_visit(node)


def _move(tree: ast.Module, nodes: list[ast.AST]) -> None:
    """`from collections import ChainMap, deque` takes each from where it is."""
    modules = {m for m, _ in MOVED}
    wanted: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id, node.attr) in MOVED:
            home = MOVED[node.value.id, node.attr]
            node.value.id = home
            wanted[home] = home
        body = [getattr(node, f) for f in ("body", "orelse", "finalbody") if isinstance(getattr(node, f, None), list)]
        for stmts in body:
            for i, stmt in reversed(list(enumerate(stmts))):
                if not isinstance(stmt, ast.ImportFrom) or stmt.module not in modules or stmt.level:
                    continue
                moved = [a for a in stmt.names if (stmt.module, a.name) in MOVED]
                if not moved:
                    continue
                stmt.names = [a for a in stmt.names if a not in moved]
                new = [ast.copy_location(ast.ImportFrom(MOVED[stmt.module, a.name], [a], 0), stmt) for a in moved]
                stmts[i:i + 1] = ([stmt] if stmt.names else []) + new
    for home in wanted:
        new_import = ast.fix_missing_locations(ast.Import([ast.alias(home)]))
        at = next((i + 1 for i, s in enumerate(tree.body) if isinstance(s, ast.ImportFrom) and s.module == "__future__"), 0)
        tree.body.insert(at, new_import)
