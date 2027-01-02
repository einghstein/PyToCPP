"""__init_subclass__ and keywords in the class statement.

    class Square(Shape, kind="square"): ...   =>   class Square(Shape): ...
                                                   Square.__init_subclass__(kind="square")

The method is an ordinary classmethod then.  Runs for the whole program before names are declared, so base classes are
found by name alone; check_subclass_hooks() makes sure later that no class was missed.
"""
from __future__ import annotations

import ast

from .container_classes import bodies, family
from .errors import TranslateError
from .model import ClassInfo, ModuleInfo

HOOK = "__init_subclass__"
_HARMLESS = {"dataclass", "total_ordering", "final", "runtime_checkable"}


def _hook(cls: ast.ClassDef) -> ast.FunctionDef | None:
    return next((s for s in cls.body if isinstance(s, ast.FunctionDef) and s.name == HOOK), None)


def call_subclass_hooks(modules: list[ModuleInfo]) -> None:
    with_hook = [(m, c, hook) for m in modules for c in ast.walk(m.tree) if isinstance(c, ast.ClassDef)
                 and (hook := _hook(c)) is not None]
    if not with_hook:
        return
    related = family([m.tree for m in modules], {c.name for _, c, _ in with_hook})
    for module, cls, hook in with_hook:
        for base in cls.bases:
            if ast.unparse(base).split("[")[0].split(".")[-1] in related:
                raise TranslateError(f"{HOOK} in a class whose parent also has one is not supported", hook, module.path)
        if not any(isinstance(d, ast.Name) and d.id == "classmethod" for d in hook.decorator_list):
            hook.decorator_list.insert(0, ast.copy_location(ast.Name("classmethod", ast.Load()), hook))
        _End(module, hook).visit(hook)
        if not hook.body:
            hook.body.append(ast.copy_location(ast.Pass(), hook))
    for module in modules:
        for body in bodies(module.tree):
            for cls in [s for s in body if isinstance(s, ast.ClassDef)]:
                if not any(ast.unparse(b).split("[")[0].split(".")[-1] in related for b in cls.bases):
                    continue
                for d in cls.decorator_list:
                    name = d.func if isinstance(d, ast.Call) else d
                    if ast.unparse(name).split(".")[-1] not in _HARMLESS:
                        raise TranslateError(f"a class decorator together with {HOOK} is not supported", d, module.path)
                given = [k for k in cls.keywords if k.arg != "metaclass"]
                for k in given:
                    if k.arg is None or any(isinstance(n, (ast.Call, ast.Lambda, ast.NamedExpr, ast.Await))
                                            for n in ast.walk(k.value)):
                        raise TranslateError("only simple values are supported as class keyword arguments", k.value,
                                             module.path, "give the value a name before the class statement")
                cls.keywords = [k for k in cls.keywords if k.arg == "metaclass"]
                func = ast.Attribute(ast.Name(cls.name, ast.Load()), HOOK, ast.Load())
                call = ast.Expr(ast.Call(func, [], given))
                for n in (call, call.value, func, func.value):
                    ast.copy_location(n, cls)
                body.insert(body.index(cls) + 1, call)
                cls.calls_hook = True                         # type: ignore[attr-defined]


class _End(ast.NodeTransformer):
    """`super().__init_subclass__(**kwargs)` ends at `object`, which accepts no keywords."""

    def __init__(self, module: ModuleInfo, hook: ast.FunctionDef) -> None:
        self.module = module
        self.first = (hook.args.posonlyargs + hook.args.args)[0].arg if hook.args.posonlyargs + hook.args.args else "cls"

    def visit_Expr(self, node: ast.Expr) -> ast.AST | None:
        call = node.value
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == HOOK):
            return node
        if ast.unparse(call.func.value) != "super()" or call.args or len(call.keywords) > 1 \
                or any(k.arg is not None or not isinstance(k.value, ast.Name) for k in call.keywords):
            raise TranslateError(f"this call of {HOOK} is not supported", node, self.module.path,
                                 f"write super().{HOOK}(**kwargs)")
        if not call.keywords:
            return ast.copy_location(ast.Pass(), node)
        name = call.keywords[0].value.id                      # type: ignore[attr-defined]
        text = (f"if {name}:\n    raise TypeError(f'{{{self.first}.__name__}}.{HOOK}() takes no keyword arguments')")
        made = ast.parse(text).body[0]
        made.const = None                                     # type: ignore[attr-defined]
        for n in ast.walk(made):
            if isinstance(n, (ast.stmt, ast.expr)):
                ast.copy_location(n, node)
        return made


def check_subclass_hooks(classes: list[ClassInfo]) -> None:
    for cls in classes:
        if not getattr(cls.node, "calls_hook", False) and any(
                not c.is_stub and HOOK in c.methods for c in cls.mro[1:]):
            raise TranslateError(f"cannot tell that '{cls.name}' has a parent with {HOOK}", cls.node, cls.module.path,
                                 "name the parent class directly in the class statement")


__all__ = ["call_subclass_hooks", "check_subclass_hooks"]
