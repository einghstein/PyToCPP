"""Your own decorators on methods, rewritten before anything else looks at the program.

    class Shop:                                 class Shop:
        @log                                        def sell_undecorated(self, item, n=1): ...
        def sell(self, item, n=1): ...
                                                    def sell(self, *args, **kwargs):
                                                        return Shop_sell(self, *args, **kwargs)

                                                Shop_sell = log(Shop.sell_undecorated)

The new ``sell`` hands its arguments on exactly as they were given, because the decorator can
see that (it may print them).  It therefore takes

* the parameters of the function the decorator returns, when those are written out,
* the parameters of the method itself, when every call must look the same: the decorator returns
  the method unchanged, the method is an operator such as __add__, or it has no optional
  parameters and nothing in the program calls it with keywords,
* ``*args, **kwargs`` otherwise.

Built-in decorators above yours (@property, @staticmethod) stay on the new method, those below
yours (@functools.cache) stay on the original.
"""
from __future__ import annotations

import ast
import builtins
import copy
from pathlib import Path
from typing import Any, Optional, Union

from ..errors import TranslateError
from ..loader import LIBRARY
from ..model import ModuleInfo

SAME = "same"                                    # the decorator returns the method itself
Shape = Union[ast.arguments, str, None]          # None: unknown, or it takes anything
Found = tuple[str, Any, Optional[ModuleInfo]]    # kind, node, module it belongs to


def rewrite_decorated_methods(modules: list[ModuleInfo]) -> None:
    calls: Optional[_Calls] = None
    for module in modules:
        names = _Names(module)
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ClassDef) and any(
                    names.is_user(d, node) for f in node.body if isinstance(f, ast.FunctionDef)
                    for d in f.decorator_list):
                calls = calls or _Calls(modules)
                _Rewriter(module, names, calls).run()
                break


def rewrite_decorated_classes(modules: list[ModuleInfo]) -> None:
    """A decorator that gives its class back, such as one that puts it into a table:

        @register                                   class Dog: ...
        class Dog: ...                              register(Dog)
    """
    for module in modules:
        names: Optional[_Names] = None
        for parent in ast.walk(module.tree):
            if isinstance(parent, ast.ClassDef):
                continue                                      # refused in classes.py
            for part in ("body", "orelse", "finalbody"):
                body = getattr(parent, part, None)
                for node in list(body) if isinstance(body, list) else []:
                    if isinstance(node, ast.ClassDef) and node.decorator_list:
                        names = names or _Names.of(module)
                        at = body.index(node) + 1
                        body[at:at] = _class_calls(node, names)


def _class_calls(node: ast.ClassDef, names: _Names) -> list[ast.stmt]:
    mine = [d for d in node.decorator_list if names.is_user(d, node)]
    if len(mine) > 1 and any(isinstance(n, ast.Call) for d in mine if isinstance(d, ast.Call)
                             for a in (*d.args, *d.keywords) for n in ast.walk(a)):
        return []                                             # the order of these calls matters
    calls: list[ast.stmt] = []
    for d in mine:
        if not names.gives_back(d):
            raise TranslateError(f"class decorator '{ast.unparse(d)}' is not supported: it does not simply "
                                 "return the class", d, names.module.path)
        node.decorator_list.remove(d)
        call = ast.Expr(ast.Call(d, [ast.Name(node.name, ast.Load())], []))
        for n in ast.walk(call):
            if isinstance(n, (ast.expr, ast.stmt)) and not hasattr(n, "lineno"):
                ast.copy_location(n, d)
        calls.insert(0, call)                                 # the lowest one comes first
    return calls


class _Lazy(dict):                                          # type: ignore[type-arg]
    """`from m import x` is only followed when somebody asks for x."""

    def get(self, name, otherwise=None):                      # type: ignore[no-untyped-def]
        found, seen = super().get(name, otherwise), set()
        while found is not None and found[0] == "from":
            if (found[1], found[2].name) in seen:
                return ("unknown", None, None)
            seen.add((found[1], found[2].name))
            names = _Names.of(found[2])
            found = dict.get(names.found, found[1]) or names.member(found[1])
        return found


class _Names:
    """What the names of a module stand for, as far as the source text tells."""

    def __init__(self, module: ModuleInfo):
        self.module = module
        self.found: dict[str, Found] = _Lazy()
        module.names_in_text = self                           # type: ignore[attr-defined]
        self._collect(module.tree.body)

    @staticmethod
    def of(module: ModuleInfo) -> _Names:
        """Made once: modules may import each other in a circle."""
        return getattr(module, "names_in_text", None) or _Names(module)

    def _collect(self, body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, ast.FunctionDef):
                self.found[node.name] = ("def", node, self.module)
            elif isinstance(node, ast.ClassDef):
                self.found[node.name] = ("class", node, self.module)
            elif isinstance(node, ast.Import):
                for name, target in getattr(node, "bindings", []):
                    self.found[name] = ("module", target, None)
            elif isinstance(node, ast.ImportFrom):
                self._import_from(node)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.found[target.id] = ("value", node.value, self.module)
            elif isinstance(node, (ast.If, ast.Try, ast.With)):
                for part in ("body", "orelse", "handlers", "finalbody"):
                    for child in getattr(node, part, []):
                        self._collect(child.body if isinstance(child, ast.ExceptHandler) else [child])

    def _import_from(self, node: ast.ImportFrom) -> None:
        source = getattr(node, "module_obj", None)
        for alias in node.names:
            name = alias.asname or alias.name
            inner = getattr(node, "submodules", {}) or {}
            if alias.name in inner:
                self.found[name] = ("module", inner[alias.name], None)
            elif isinstance(source, ModuleInfo):
                if alias.name == "*":
                    self.found.update(_Names.of(source).found)
                else:
                    self.found[name] = ("from", alias.name, source)
            else:
                self.found[name] = ("library", None, None)

    def member(self, name: str) -> Found:
        """What another module gets when it asks for ``name``."""
        ours = LIBRARY in Path(self.module.path).parents      # contextlib.contextmanager is not in the file
        return self.found.get(name, ("library" if ours else "unknown", None, None))

    def resolve(self, node: ast.expr) -> Found:
        if isinstance(node, ast.Name):
            if node.id in self.found:
                return self.found.get(node.id)               # type: ignore[return-value]
            return ("library" if hasattr(builtins, node.id) else "unknown", None, None)
        if isinstance(node, ast.Attribute):
            kind, target, _ = self.resolve(node.value)
            if kind == "module" and isinstance(target, ModuleInfo):
                return _Names.of(target).member(node.attr)
            return ("library" if kind in ("module", "library") else "unknown", None, None)
        return ("unknown", None, None)

    def is_user(self, decorator: ast.expr, cls: ast.ClassDef) -> bool:
        target = decorator
        while isinstance(target, ast.Call):
            target = target.func
        if isinstance(target, ast.Attribute) and target.attr in ("setter", "getter", "deleter") \
                and isinstance(target.value, ast.Name) and (
                    target.value.id not in self.found         # the property of this class comes first
                    or any(isinstance(n, ast.FunctionDef) and n.name == target.value.id for n in cls.body)):
            return False
        return self.resolve(target)[0] != "library"

    # -- the function a decorator returns -------------------------------------------
    def shape(self, decorator: ast.expr) -> Shape:
        """The parameters of the function that replaces the method."""
        maker = self._maker(decorator)
        if maker is None or not maker.args.args:
            return None
        shapes: list[Shape] = []
        for value in _returned(maker):
            if isinstance(value, ast.Name) and value.id == maker.args.args[0].arg:
                shapes.append(SAME)
                continue
            inner = value if isinstance(value, ast.Lambda) else _nested(maker, value)
            if inner is None:
                return None
            shapes.append(inner.args)
        return shapes[0] if len(shapes) == 1 else None

    def gives_back(self, decorator: ast.expr) -> bool:
        """Does the decorator always return what it was given?"""
        maker = self._maker(decorator)
        if maker is None or not maker.args.args:
            return False
        given = maker.args.args[0].arg
        stored = any(isinstance(n, ast.Name) and n.id == given and not isinstance(n.ctx, ast.Load)
                     for n in ast.walk(maker))
        results = _returned(maker)
        return isinstance(maker.body[-1], ast.Return) and not stored and all(isinstance(r, ast.Name) and r.id == given for r in results)

    def _maker(self, decorator: ast.expr) -> Optional[ast.FunctionDef]:
        """The function that receives the method: `log`, or what `retry(3)` returns."""
        if isinstance(decorator, ast.Call):
            outer = self._maker(decorator.func)
            results = _returned(outer) if outer is not None else []
            found = _nested(outer, results[0]) if len(results) == 1 else None
            return found if isinstance(found, ast.FunctionDef) else None
        kind, node, module = self.resolve(decorator)
        if kind == "def" and not node.decorator_list:
            return node
        if kind == "value" and module is not None:
            return (self if module is self.module else _Names.of(module))._maker(node)
        return None


def _own_nodes(func: ast.FunctionDef):
    """The statements of a function without those of functions inside it."""
    todo: list[ast.AST] = list(func.body)
    while todo:
        node = todo.pop(0)
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Lambda)):
            todo += ast.iter_child_nodes(node)


def _returned(func: ast.FunctionDef) -> list[ast.expr]:
    return [n.value for n in _own_nodes(func) if isinstance(n, ast.Return) and n.value is not None]


def _nested(func: ast.FunctionDef, value: ast.expr) -> Optional[ast.FunctionDef]:
    """The function defined inside ``func`` that ``value`` names, if there is just one."""
    if not isinstance(value, ast.Name):
        return None
    found = [n for n in _own_nodes(func) if isinstance(n, ast.FunctionDef) and n.name == value.id]
    rebound = any(isinstance(n, ast.Name) and n.id == value.id and isinstance(n.ctx, ast.Store)
                  for n in _own_nodes(func))
    return found[0] if len(found) == 1 and not rebound and not found[0].decorator_list[1:] else None


class _Calls:
    """Method names that some call uses with keywords or `*`, or that are used as values."""

    def __init__(self, modules: list[ModuleInfo]):
        self.irregular: set[str] = set()
        for module in modules:
            called = set()
            for node in ast.walk(module.tree):
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Attribute):
                        called.add(node.func)
                        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                            self.irregular.add(node.func.attr)
                    self.irregular |= {a.value for a in node.args if isinstance(a, ast.Constant)
                                       and isinstance(a.value, str)}       # getattr(x, "sell")
            self.irregular |= {n.attr for n in ast.walk(module.tree)
                               if isinstance(n, ast.Attribute) and n not in called}


class _Rewriter:
    def __init__(self, module: ModuleInfo, names: _Names, calls: _Calls):
        self.module = module
        self.names = names
        self.calls = calls
        self.taken = {n.id for n in ast.walk(module.tree) if isinstance(n, ast.Name)} \
            | set(names.found)

    def fail(self, message: str, node: ast.AST, hint: Optional[str] = None) -> TranslateError:
        return TranslateError(message, node, self.module.path, *([hint] if hint else []))

    def run(self) -> None:
        self.block(self.module.tree.body)
        for node in ast.walk(self.module.tree):
            if isinstance(node, ast.ClassDef):
                for func in node.body:
                    if isinstance(func, ast.FunctionDef):
                        for d in func.decorator_list:
                            if self.names.is_user(d, node):
                                raise self.fail("user decorators on the methods of a class inside "
                                                "a function or class are not supported", d,
                                                "move the class to the top level of the module")

    def block(self, body: list[ast.stmt]) -> None:
        index = 0
        while index < len(body):
            node = body[index]
            index += 1
            if isinstance(node, ast.ClassDef):
                after = self.rewrite(node)
                body[index:index] = after
                index += len(after)
            elif isinstance(node, (ast.If, ast.Try, ast.With)):
                for part in ("body", "orelse", "finalbody"):
                    self.block(getattr(node, part, []))
                for handler in getattr(node, "handlers", []):
                    self.block(handler.body)

    def rewrite(self, cls: ast.ClassDef) -> list[ast.stmt]:
        """Rewrites the methods of one class; returns the statements that follow it."""
        after: list[ast.stmt] = []
        body: list[ast.stmt] = []
        local = {n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        for func in cls.body:
            mine = [i for i, d in enumerate(func.decorator_list) if self.names.is_user(d, cls)] \
                if isinstance(func, ast.FunctionDef) else []
            if not mine:
                body.append(func)
                continue
            for i in mine:
                self.check(func, func.decorator_list[i], local)
            body += self.split(cls, func, mine, after)
        cls.body = body
        return after

    def check(self, func: ast.FunctionDef, decorator: ast.expr, local: set[str]) -> None:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        kind, _, _ = self.names.resolve(target)
        if kind == "class":
            raise self.fail("a class cannot decorate a method: like Python, it would not receive "
                            "the object", decorator, "use a function as the decorator")
        if isinstance(target, ast.Name) and kind == "unknown":
            if target.id in local:
                raise self.fail("a decorator defined inside the class is not supported", decorator,
                                "move it out of the class")
            raise self.fail(f"name '{target.id}' is not defined", decorator)

    # -- one method ------------------------------------------------------------------
    def split(self, cls: ast.ClassDef, func: ast.FunctionDef, mine: list[int],
              after: list[ast.stmt]) -> list[ast.stmt]:
        decorators = func.decorator_list
        above = [d for d in decorators[:mine[0]]]
        below = [d for d in decorators[mine[-1] + 1:]]
        between = [decorators[i] for i in range(mine[0], mine[-1]) if i not in mine]
        if between:
            raise self.fail("a built-in decorator between two of your own is not supported",
                            between[0])
        for d in decorators:
            if isinstance(d, ast.Name) and d.id == "classmethod":
                raise self.fail("user decorators on class methods are not supported", d,
                                "decorate a function that the class method calls")
        if any(_last_name(d) == "staticmethod" or self.is_property(d) for d in below):
            raise self.fail("@staticmethod and @property must stand above your own decorator",
                            below[0])
        abstract = [d for d in below if _last_name(d) == "abstractmethod"]
        below = [d for d in below if d not in abstract]
        static = any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in above)
        setter = any(isinstance(d, ast.Attribute) and d.attr == "setter" for d in above)
        plain = func.name.strip("_") + ("_setter" if setter else "")
        inner = f"{plain}_undecorated"
        if cls.bases:                            # no base class may have the same name
            inner = f"{cls.name}_{inner}"
        outer = f"{cls.name}_{plain}"
        while outer in self.taken:
            outer += "_"
        self.taken.add(outer)

        original = copy.copy(func)
        original.name = inner
        shown = getattr(func, "shown_name", func.name)        # __x is _C__x by now
        original.shown_name = shown                           # type: ignore[attr-defined]
        original.decorator_list = below + ([ast.copy_location(ast.Name("staticmethod", ast.Load()),
                                                              func)] if static else [])
        value: ast.expr = ast.Attribute(ast.Name(cls.name, ast.Load()), inner, ast.Load())
        for i in reversed(mine):
            value = ast.copy_location(ast.Call(decorators[i], [value], []), decorators[i])
        assign = ast.Assign([ast.Name(outer, ast.Store())], value)
        after.append(self.at(assign, decorators[mine[0]]))

        accessor = setter or any(self.is_property(d) for d in above)
        args = self.signature(func, [decorators[i] for i in mine], static, accessor)
        given = [ast.Name(a.arg, ast.Load()) for a in args.posonlyargs + args.args]
        if args.vararg:
            given.append(ast.Starred(ast.Name(args.vararg.arg, ast.Load()), ast.Load()))
        words = [ast.keyword(a.arg, ast.Name(a.arg, ast.Load())) for a in args.kwonlyargs]
        if args.kwarg:
            words.append(ast.keyword(None, ast.Name(args.kwarg.arg, ast.Load())))
        call = ast.Call(ast.Name(outer, ast.Load()), given, words)
        last: ast.stmt = ast.Expr(call) if func.name == "__init__" or setter else ast.Return(call)
        forward = ast.FunctionDef(func.name, args, [last], above + abstract, None, None)
        forward.type_params = []
        forward.shown_name = shown                            # type: ignore[attr-defined]
        self.at(forward, func)
        return [original, forward]

    @staticmethod
    def is_property(d: ast.expr) -> bool:
        return _last_name(d) in ("property", "cached_property")

    @staticmethod
    def at(node: Any, place: ast.AST) -> Any:
        """Gives every new node a position in the source."""
        for n in ast.walk(node):
            if not hasattr(n, "lineno") and isinstance(n, (ast.expr, ast.stmt, ast.arg, ast.keyword)):
                ast.copy_location(n, place)
        return node

    def signature(self, func: ast.FunctionDef, mine: list[ast.expr], static: bool,
                  accessor: bool) -> ast.arguments:
        """The parameters of the forwarding method."""
        if accessor:                             # nobody can call it with other arguments
            return self.copied(func.args, static, annotations=True)
        for decorator in mine:
            shape = self.names.shape(decorator)
            if shape == SAME:
                continue
            if shape is None or not isinstance(shape, ast.arguments):
                break
            named = shape.posonlyargs + shape.args
            if (static or named) and not (shape.vararg and shape.kwarg) \
                    and all(d is None or isinstance(d, ast.Constant)
                            for d in shape.defaults + shape.kw_defaults):
                return self.copied(shape, static, annotations=False)
            break
        else:                                    # every decorator returns the method itself
            return self.copied(func.args, static, annotations=True)
        a = func.args
        operator = func.name.startswith("__") and func.name.endswith("__") \
            and func.name not in ("__init__", "__call__")
        fixed = not (a.defaults or a.vararg or a.kwarg or a.kwonlyargs)
        if fixed and (operator or func.name != "__init__" and func.name != "__call__"
                      and func.name not in self.calls.irregular):
            return self.copied(a, static, annotations=True)
        own = [] if static else [ast.arg("self")]
        return ast.arguments([], own, ast.arg("args"), [], [], ast.arg("kwargs"), [])

    @staticmethod
    def copied(shape: ast.arguments, static: bool, annotations: bool) -> ast.arguments:
        args = copy.deepcopy(shape)
        every = args.posonlyargs + args.args + args.kwonlyargs
        for a in every + [x for x in (args.vararg, args.kwarg) if x]:
            if not annotations:
                a.annotation = None
        named = args.posonlyargs or args.args
        if not static and named:
            if all(a.arg != "self" for a in every[1:]):
                named[0].arg = "self"
        return args


def _last_name(node: ast.expr) -> str:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


__all__ = ["rewrite_decorated_methods"]
