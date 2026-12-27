"""Scopes and name lookup, exactly as Python does it."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

from ..errors import TranslateError
from ..loader import LIBRARY
from ..model import (
    ClassInfo, FuncInfo, ModuleInfo, Special, StubModule, StubValue, TypeAlias,
)
from ..names import cpp_ident
from ..stubs import StubRegistry


@dataclass(eq=False)
class ImportRef:
    """`from module import name`, looked up when first used (imports can be circular)."""

    module: Any
    name: str
    node: ast.ImportFrom


@dataclass(eq=False)
class Scope:
    kind: str                          # 'module' 'class' 'function' 'block'
    parent: Optional["Scope"]
    module: ModuleInfo
    func: Optional[FuncInfo] = None    # function whose code runs here
    cls: Optional[ClassInfo] = None    # class scopes only
    names: dict[str, Any] = field(default_factory=dict)
    globals: set[str] = field(default_factory=set)
    nonlocals: set[str] = field(default_factory=set)
    single: dict[str, ast.stmt] = field(default_factory=dict)  # names bound by exactly
                                       # one plain assignment: candidates for type aliases

    @property
    def owner(self) -> Union[FuncInfo, ModuleInfo]:
        return self.func or self.module

    def module_scope(self) -> "Scope":
        return self.module.scope       # type: ignore[attr-defined]


# Builtins that exist in Python but that the translator refuses, with the reason.
UNSUPPORTED_BUILTINS = {
    "eval": "code created at run time cannot be translated",
    "exec": "code created at run time cannot be translated",
    "compile": "code created at run time cannot be translated",
    "globals": "the C++ program has no dictionary of its variables",
    "locals": "the C++ program has no dictionary of its variables",
    "dir": "C++ objects do not list their attributes",
    "__import__": "modules are resolved before the program runs",
    "complex": "complex numbers are not supported by the C++ runtime",
    "breakpoint": "there is no Python debugger in the C++ program",
    "help": "there is no Python help in the C++ program",
}
# Builtins without a stub that inference and codegen handle by name.
SPECIAL_BUILTINS = {"print", "isinstance", "issubclass", "type", "super", "hasattr", "getattr",
                    "setattr", "delattr", "vars", "callable", "property", "staticmethod", "classmethod",
                    "NotImplemented", "Ellipsis", "__name__", "__file__", "__doc__", "exit", "quit",
                    "__debug__"}


class Lookup:
    def __init__(self, registry: StubRegistry):
        self.registry = registry

    # -- names ---------------------------------------------------------------
    def find(self, name: str, scope: Scope) -> Any:
        """The symbol ``name`` means in ``scope``, or None when it is unknown."""
        s: Optional[Scope] = scope
        first = True
        while s is not None:
            if s.kind == "class" and not first:
                s = s.parent
                continue
            if name in s.globals:
                s = s.module_scope()
            if name in s.names and name not in s.nonlocals:
                return self.deref(s.names[name])
            first = False
            s = s.parent
        return self.builtin(name)

    def builtin(self, name: str) -> Any:
        return Special("builtins", name) if name in SPECIAL_BUILTINS else \
            self.stub_member(self.registry.builtins, name)

    def deref(self, symbol: Any) -> Any:
        seen = 0
        while isinstance(symbol, ImportRef):
            seen += 1
            if seen > 50:
                raise TranslateError(f"circular import of '{symbol.name}'", symbol.node)
            symbol = self.imported(symbol)
        return symbol

    def imported(self, ref: ImportRef) -> Any:
        module = ref.module
        if not module.is_stub and module.scope.names.get(ref.name) is ref:
            found = ref.node.submodules.get(ref.name)        # `from . import x` in the package itself
        else:
            found = self.member(module, ref.name)
        if found is None:
            found = ref.node.submodules.get(ref.name)        # type: ignore[attr-defined]
        if found is None:
            raise TranslateError(f"cannot import name '{ref.name}' from '{module.name}'"
                                 + (" (not supported by the C++ runtime)" if module.is_stub else ""),
                                 ref.node)
        return found

    def member(self, module: Any, name: str) -> Any:
        """Attribute ``name`` of a module object, or None."""
        if module.is_stub:
            return self.stub_member(module, name)
        names = module.scope.names
        if name in names:
            return self.deref(names[name])
        if name in module.submodules:
            return module.submodules[name]
        if LIBRARY in Path(module.path).parents:              # contextlib.contextmanager
            specials = self.registry.module(module.name)
            return specials.specials.get(name) if specials is not None else None
        return None

    def stub_member(self, module: StubModule, name: str) -> Any:
        if module.name == "dataclasses" and name == "FrozenInstanceError":
            return self.registry.cls("_FrozenInstanceError")
        if name in module.specials:
            return module.specials[name]
        if name in module.functions:
            return module.functions[name]
        if name in module.classes:
            return module.classes[name]
        if name in module.values:
            namespace = "py" if module.name == "builtins" else \
                "py::" + cpp_ident(module.name.replace(".", "_"))
            cache = module.__dict__.setdefault("value_cache", {})
            if name not in cache:
                cache[name] = StubValue(module.name, name, module.values[name],
                                        f"{namespace}::{cpp_ident(name)}")
            return cache[name]
        submodules = module.__dict__.get("submodules", {})
        if name in submodules:
            return submodules[name]
        return self.registry.module(f"{module.name}.{name}") if module.name != "builtins" else None

    # -- expressions that name something statically --------------------------
    def static(self, node: Optional[ast.expr], scope: Scope) -> Any:
        """What a Name or dotted name refers to, without evaluating anything."""
        if isinstance(node, ast.Name):
            return self.find(node.id, scope)
        if isinstance(node, ast.Attribute):
            base = self.static(node.value, scope)
            if isinstance(base, (ModuleInfo, StubModule)):
                return self.member(base, node.attr)
            if isinstance(base, ClassInfo):
                return base.nested.get(node.attr)
        return None


def is_special(symbol: Any, *names: str) -> bool:
    """Is ``symbol`` one of these typing / dataclasses / ... names?"""
    return isinstance(symbol, Special) and (symbol.name in names or symbol.full in names)


__all__ = ["ImportRef", "Scope", "Lookup", "is_special", "TypeAlias",
           "UNSUPPORTED_BUILTINS", "SPECIAL_BUILTINS"]
