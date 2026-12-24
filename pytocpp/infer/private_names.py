"""Private names: inside class Account, `self.__balance` means `self._Account__balance`.

Python spells every identifier of a class body that starts with two underscores (and does not
end with two) that way, so a subclass can have a `__balance` of its own.
"""
from __future__ import annotations

import ast


def rewrite_private_names(tree: ast.Module) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            _Mangler(None).visit(tree)
            return


class _Mangler(ast.NodeVisitor):
    def __init__(self, cls: str | None) -> None:
        self.prefix = f"_{cls.lstrip('_')}" if cls and cls.strip("_") else None

    def name(self, name: str) -> str:
        private = name.startswith("__") and not name.endswith("__") and "." not in name
        return self.prefix + name if self.prefix and private else name

    def generic_visit(self, node: ast.AST) -> None:
        for field in ("id", "attr", "name", "arg", "asname", "rest"):
            value = getattr(node, field, None)
            if isinstance(value, str):
                changed = self.name(value)
                if changed != value:
                    setattr(node, field, changed)
                    if isinstance(node, ast.FunctionDef):
                        node.shown_name = value               # type: ignore[attr-defined]
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            node.names = [self.name(n) for n in node.names]
        elif isinstance(node, ast.MatchClass):
            node.kwd_attrs = [self.name(n) for n in node.kwd_attrs]
        super().generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for outside in (*node.decorator_list, *node.bases, *node.keywords):
            self.visit(outside)
        inside = _Mangler(node.name)
        for stmt in node.body:
            inside.visit(stmt)
        node.class_name, node.name = node.name, self.name(node.name)   # type: ignore[attr-defined]
