"""Attributes of a function: `f.calls = 0` is the global variable `_f_calls = 0`.

Only for a plain function of the module, whose name means nothing else in it, and attributes that a statement of the
module itself sets.  Everything else stays as it is and is refused later.
"""
from __future__ import annotations

import ast
from collections import Counter


def rewrite_function_attributes(tree: ast.Module) -> None:
    functions = {s.name for s in tree.body if isinstance(s, ast.FunctionDef) and not s.decorator_list}
    wanted = {(t.value.id, t.attr) for s in tree.body if isinstance(s, (ast.Assign, ast.AnnAssign))
              for t in (s.targets if isinstance(s, ast.Assign) else [s.target])
              if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in functions
              and not t.attr.startswith("__")}
    if not wanted:
        return
    bound = bound_names(tree)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | set(bound)
    names = {}
    for func, attr in sorted(wanted):
        if bound[func] == 1:
            name = f"_{func}_{attr}"
            while name in used:
                name += "_"
            used.add(name)
            names[func, attr] = name
    _Rename(names).visit(tree)


def bound_names(tree: ast.Module) -> Counter[str]:
    """How often each name is given a meaning, in any scope of the module."""
    out: Counter[str] = Counter()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out[n.name] += 1
        elif isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
            out[n.id] += 1
        elif isinstance(n, ast.arg):
            out[n.arg] += 1
        elif isinstance(n, ast.alias):
            out[n.asname or n.name.split(".")[0]] += 1
        elif isinstance(n, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and n.name:
            out[n.name] += 1
        elif isinstance(n, ast.MatchMapping) and n.rest:
            out[n.rest] += 1
    return out


class _Rename(ast.NodeTransformer):
    def __init__(self, names: dict[tuple[str, str], str]) -> None:
        self.names = names
        self.stored: list[set[str]] = [set()]

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        name = self.names.get((node.value.id, node.attr)) if isinstance(node.value, ast.Name) else None
        if name is None:
            return node
        if not isinstance(node.ctx, ast.Load):
            self.stored[-1].add(name)
        return ast.copy_location(ast.Name(name, node.ctx), node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            node.simple = 1
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.stored.append(set())
        self.generic_visit(node)
        self._globals(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        self.stored.append(set())
        self.generic_visit(node)
        self._globals(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        self.stored.append(set())
        self.generic_visit(node)
        self._globals(node)
        return node

    def _globals(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        stored = self.stored.pop()
        if stored:
            first = 1 if ast.get_docstring(node, clean=False) is not None else 0
            node.body.insert(first, ast.copy_location(ast.Global(sorted(stored)), node.body[0]))


__all__ = ["rewrite_function_attributes"]
