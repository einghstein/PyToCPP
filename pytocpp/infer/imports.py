"""`from m import x`: check that x exists and copy variables that change later.

Python copies the value of ``x`` when the import runs. Sharing one C++ variable is the
same thing as long as nobody assigns ``m.x`` afterwards; if somebody does, the import
becomes ``from m import ...; x = m.x`` with a variable of its own.
"""

from __future__ import annotations

import ast
from typing import Any

from ..errors import TranslateError
from ..model import ModuleInfo, VarInfo
from .declare import Declarer
from .symbols import ImportRef, Lookup, Scope


def settle_imports(modules: list[ModuleInfo], declarer: Declarer, lookup: Lookup) -> None:
    for module in modules:
        _mark_outside_assignments(module, lookup)
    refs = [(scope, name, ref) for scope in declarer.scopes
            for name, ref in scope.names.items() if isinstance(ref, ImportRef)]
    copies: dict[ast.ImportFrom, list[ast.stmt]] = {}
    for scope, name, ref in refs:
        try:
            if not ref.node.type_only:                        # type: ignore[attr-defined]
                lookup.deref(ref)                             # does it exist?
        except TranslateError as exc:
            exc.path = exc.path or scope.module.path
            raise
        if ref.module.is_stub or scope.kind == "class":
            continue
        info = _origin(ref)
        if info is not None and getattr(info, "global_rebound", False):
            copies.setdefault(ref.node, []).append(_copy(scope, name, ref, declarer))
    if copies:
        for module in modules:
            _Insert(copies).visit(module.tree)


def hidden_module(scope: Scope, module: Any) -> ast.Name:
    """A name for ``module`` that the program itself cannot use."""
    name = "$" + module.name
    scope.module_scope().names[name] = module
    return ast.Name(name, ast.Load())


def _origin(ref: ImportRef) -> Any:
    """The variable a chain of `from ... import x` leads to."""
    found: Any = ref
    while isinstance(found, ImportRef) and not found.module.is_stub:
        after = found.module.scope.names.get(found.name)
        found = None if after is found else after            # `from . import x` in the package itself
    return found if isinstance(found, VarInfo) else None


def _mark_outside_assignments(module: ModuleInfo, lookup: Lookup) -> None:
    """`m.x = value` in another module."""
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            owner = lookup.static(node.value, module.scope)   # type: ignore[attr-defined]
            if isinstance(owner, ModuleInfo):
                info = lookup.member(owner, node.attr)
                if isinstance(info, VarInfo):
                    info.global_rebound = True                # type: ignore[attr-defined]


def _copy(scope: Scope, name: str, ref: ImportRef, declarer: Declarer) -> ast.stmt:
    declarer.variable(name, ref.node, scope)
    value = ast.Attribute(hidden_module(scope, ref.module), ref.name, ast.Load())
    copy = ast.Assign([ast.Name(name, ast.Store())], value)
    for node in ast.walk(copy):
        if isinstance(node, (ast.expr, ast.stmt)):
            ast.copy_location(node, ref.node)
    return copy


class _Insert(ast.NodeTransformer):
    def __init__(self, copies: dict[ast.ImportFrom, list[ast.stmt]]):
        self.copies = copies

    def visit_ImportFrom(self, node: ast.ImportFrom) -> Any:
        return [node, *self.copies.get(node, ())]


__all__ = ["settle_imports", "hidden_module"]
