"""Phase 1: create the scopes, functions, classes and variables of a module.

Nothing is evaluated here; which names a function binds decides what every use of
them means (Python's rule), so all bindings are collected before any name is
looked up (resolve.py).
"""
from __future__ import annotations

import ast
from typing import Any, Iterable, Optional, Union

from ..errors import TranslateError
from ..loader import child_statements
from ..model import (
    ClassInfo, FuncInfo, ModuleInfo, ParamInfo, StubClass, TypeAlias, VarInfo,
)
from ..names import cpp_ident
from ..types import ANY, Var
from .symbols import ImportRef, Lookup, Scope, is_special

FunctionNode = Union[ast.FunctionDef, ast.Lambda]
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


# --------------------------------------------------------------------------
# Which names does a block bind?
# --------------------------------------------------------------------------
class Bindings:
    def __init__(self, body: Iterable[ast.AST]):
        self.found: dict[str, list[tuple[str, ast.AST]]] = {}
        self.globals: dict[str, ast.AST] = {}
        self.nonlocals: dict[str, ast.AST] = {}
        self.defs: list[Union[ast.FunctionDef, ast.ClassDef]] = []
        self.single: dict[str, ast.stmt] = {}
        self._masked: list[str] = []        # names of active except handlers
        self.is_generator = False
        for node in body:
            self.visit(node)

    def bind(self, name: str, how: str, node: ast.AST) -> None:
        if name not in self._masked:
            self.found.setdefault(name, []).append((how, node))

    def visit(self, node: ast.AST, in_comp: bool = False) -> None:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            self.bind(node.name, "def" if isinstance(node, ast.FunctionDef) else "class", node)
            self.defs.append(node)
            for d in node.decorator_list:
                self.visit(d)
            return
        if isinstance(node, ast.Lambda):
            return
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            self.is_generator = True
        if isinstance(node, ast.Name):
            if not isinstance(node.ctx, ast.Load) and not in_comp:
                self.bind(node.id, "var", node)
            return
        if isinstance(node, ast.NamedExpr):
            self.bind(node.target.id, "var", node.target)
            self.visit(node.value, in_comp)
            return
        if isinstance(node, COMPREHENSIONS):
            for child in ast.walk(node):
                if isinstance(child, ast.NamedExpr):
                    self.bind(child.target.id, "var", child.target)
            return
        if isinstance(node, ast.Import):
            for name, module in node.bindings:                # type: ignore[attr-defined]
                self.found.setdefault(name, []).append(("module", module))
            return
        if isinstance(node, ast.ImportFrom):
            self._import_from(node)
            return
        if isinstance(node, ast.Global):
            self.globals.update(dict.fromkeys(node.names, node))
            return
        if isinstance(node, ast.Nonlocal):
            self.nonlocals.update(dict.fromkeys(node.names, node))
            return
        if isinstance(node, ast.ExceptHandler):
            if node.type is not None:
                self.visit(node.type)
            if node.name:
                self._masked.append(node.name)
            for stmt in node.body:
                self.visit(stmt)
            if node.name:
                self._masked.pop()
            return
        if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            self.bind(node.name, "var", node)
        if isinstance(node, ast.MatchMapping) and node.rest:
            self.bind(node.rest, "var", node)
        if isinstance(node, ast.TypeAlias):
            self.bind(node.name.id, "alias", node)
            return
        if isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Await)):
            raise TranslateError("async/await is not supported", node)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            if isinstance(node.targets[0], ast.Name):
                self.single[node.targets[0].id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            self.single[node.target.id] = node
            self.bind(node.target.id, "var", node.target)
            if node.value is not None:
                self.visit(node.value)
            return
        for child in child_statements(node):
            self.visit(child)

    def _import_from(self, node: ast.ImportFrom) -> None:
        module = node.module_obj                              # type: ignore[attr-defined]
        for alias in node.names:
            name = alias.asname or alias.name
            if alias.name == "*":
                self.found.setdefault("*", []).append(("star", node))
            elif module is None:                              # unavailable, type-checking only
                self.found.setdefault(name, []).append(("unknown", node))
            else:
                self.found.setdefault(name, []).append(
                    ("import", ImportRef(module, alias.name, node)))   # type: ignore[arg-type]


# --------------------------------------------------------------------------
# `P = namedtuple("P", "x y")` becomes a class statement
# --------------------------------------------------------------------------
def desugar_namedtuples(tree: ast.Module) -> None:
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            body = getattr(node, field, None)
            if not isinstance(body, list):
                continue
            i = 0
            while i < len(body):
                stmt = body[i]
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 \
                        and isinstance(stmt.targets[0], ast.Name) and _is_nt_call(stmt.value):
                    body[i] = _namedtuple_class(stmt.value, stmt.targets[0].id)
                elif isinstance(stmt, ast.ClassDef):
                    for j, base in enumerate(stmt.bases):
                        if _is_nt_call(base):
                            name = f"{stmt.name}_fields"
                            body.insert(i, _namedtuple_class(base, name))
                            stmt.bases[j] = ast.copy_location(ast.Name(name, ast.Load()), base)
                            i += 1
                i += 1


def _is_nt_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
    return name in ("namedtuple", "NamedTuple") and len(node.args) >= 2


def _namedtuple_class(call: ast.Call, name: str) -> ast.ClassDef:
    typename = call.args[0]
    if not isinstance(typename, ast.Constant) or not isinstance(typename.value, str):
        raise TranslateError("the name of a namedtuple must be a literal string", call)
    spec = call.args[1]
    untyped = ast.Constant(...)
    fields: list[tuple[str, ast.expr]] = []
    if isinstance(spec, ast.Constant) and isinstance(spec.value, str):
        fields = [(f, untyped) for f in spec.value.replace(",", " ").split()]
    elif isinstance(spec, (ast.List, ast.Tuple)):
        for item in spec.elts:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                fields.append((item.value, untyped))
            elif isinstance(item, ast.Tuple) and len(item.elts) == 2 \
                    and isinstance(item.elts[0], ast.Constant):
                fields.append((item.elts[0].value, item.elts[1]))
            else:
                raise TranslateError("namedtuple fields must be literal names", item)
    else:
        raise TranslateError("namedtuple fields must be literal names", call)
    defaults: list[ast.expr] = []
    for keyword in call.keywords:
        if keyword.arg == "defaults" and isinstance(keyword.value, (ast.Tuple, ast.List)):
            defaults = list(keyword.value.elts)
        else:
            raise TranslateError(f"namedtuple option '{keyword.arg}' is not supported", call)
    padded: list[Optional[ast.expr]] = [None] * (len(fields) - len(defaults)) + defaults
    body: list[ast.stmt] = [
        ast.copy_location(ast.AnnAssign(ast.copy_location(ast.Name(f, ast.Store()), call),
                                        ann, default, 1), call)
        for (f, ann), default in zip(fields, padded)]
    node = ast.ClassDef(name, [], [], body or [ast.copy_location(ast.Pass(), call)], [],
                        type_params=[])
    ast.copy_location(node, call)
    ast.fix_missing_locations(node)
    node.is_namedtuple_call = True                            # type: ignore[attr-defined]
    # `Pt = namedtuple("Point", ...)`: the variable names the class in the program, the
    # string is what repr() and __name__ show (applied once inference is finished).
    node.shown_name = typename.value                          # type: ignore[attr-defined]
    return node


# --------------------------------------------------------------------------
class Declarer:
    """Creates scopes and infos; ``functions`` and ``classes`` list every one made."""

    def __init__(self, lookup: Lookup):
        self.lookup = lookup
        self.functions: list[FuncInfo] = []
        self.classes: list[ClassInfo] = []
        self.scopes: list[Scope] = []

    # -- modules -------------------------------------------------------------
    def module(self, module: ModuleInfo) -> None:
        desugar_namedtuples(module.tree)
        scope = Scope("module", None, module)
        module.scope = scope                                  # type: ignore[attr-defined]
        module.cpp_used = set()                               # type: ignore[attr-defined]
        self.scopes.append(scope)
        self._bind_all(Bindings(module.tree.body), scope)

    def unique(self, module: ModuleInfo, name: str) -> str:
        used = module.cpp_used                                # type: ignore[attr-defined]
        candidate, n = name, 1
        while candidate in used:
            n += 1
            candidate = f"{name}_{n}"
        used.add(candidate)
        return candidate

    # -- blocks --------------------------------------------------------------
    def _bind_all(self, found: Bindings, scope: Scope) -> None:
        for name, node in found.nonlocals.items():
            scope.nonlocals.add(name)
            if name in found.globals or scope.func is None:
                raise TranslateError(f"nonlocal '{name}' not allowed here", node, scope.module.path)
        for name in found.globals:
            scope.globals.add(name)
            self._global_from_function(name, found.globals[name], scope)
        for _, node in found.found.pop("*", []):
            self._import_star(node, scope)                    # type: ignore[arg-type]
        for name, sites in found.found.items():
            if name in scope.globals or name in scope.nonlocals:
                continue
            self._bind(name, sites, scope)
        for name, stmt in found.single.items():
            if len(found.found.get(name, ())) == 1 and scope.kind != "class":
                scope.single[name] = stmt
        for node in found.defs:
            if isinstance(node, ast.FunctionDef):
                if not _is_overload(node):
                    self.function(node, scope)
            else:
                self.klass(node, scope)

    def _bind(self, name: str, sites: list[tuple[str, Any]], scope: Scope) -> None:
        kinds = {how for how, _ in sites}
        if kinds <= {"def"}:
            real = [n for _, n in sites if not _is_overload(n)]
            if len(real) == 1 or scope.kind == "class":
                return                                        # function() binds it
        if kinds == {"class"}:
            if len(sites) > 1:
                raise TranslateError(f"class '{name}' is defined twice", sites[1][1],
                                     scope.module.path)
            return
        if len(kinds) == 1 and kinds <= {"module", "import"}:
            scope.names[name] = sites[-1][1]
            return
        if kinds == {"unknown"}:
            scope.names[name] = TypeAlias(name, None, scope)
            return
        if kinds == {"alias"}:
            node = sites[0][1]
            scope.names[name] = TypeAlias(name, node.value, scope)
            node.skip = True
            return
        if "class" in kinds or "module" in kinds or "import" in kinds:
            raise TranslateError(f"'{name}' is both imported or a class and assigned elsewhere",
                                 _location(sites), scope.module.path)
        if scope.kind == "class":
            if "def" not in kinds:
                scope.names[name] = None                      # classes.py decides what it is
            return
        self.variable(name, _location(sites), scope)

    def variable(self, name: str, node: Optional[ast.AST], scope: Scope,
                 kind: Optional[str] = None) -> VarInfo:
        if kind is None:
            kind = "local" if scope.func else "global"
        cpp = cpp_ident(name)
        if kind == "global":
            cpp = self.unique(scope.module, cpp)
        info = VarInfo(name, cpp, kind, Var(), scope.owner, node)
        info.bindings = []                                    # type: ignore[attr-defined]
        scope.names[name] = info
        if kind == "global":
            scope.module.globals[name] = info
        elif scope.func is not None and scope.kind == "function":
            scope.func.locals[name] = info
        return info

    def _global_from_function(self, name: str, node: ast.AST, scope: Scope) -> None:
        top = scope.module_scope()
        if name not in top.names:
            self.variable(name, node, top, "global")
        info = top.names[name]
        if isinstance(info, VarInfo) and scope is not top:
            info.global_rebound = True                        # type: ignore[attr-defined]

    def _import_star(self, node: ast.ImportFrom, scope: Scope) -> None:
        if scope.kind != "module":
            raise TranslateError("import * only allowed at module level", node, scope.module.path)
        module = node.module_obj                              # type: ignore[attr-defined]
        if module.is_stub:
            names = [*module.functions, *module.classes, *module.values, *module.specials]
            names = [n for n in names if not n.startswith("_")]
            names += [n for n in module.__dict__.get("submodules", {})]
            if module.name == "pygame":                       # `import *` gives its modules too
                folder = self.lookup.registry.directory
                names += [p.stem.split(".")[1] for p in sorted(folder.glob("pygame.*.pyi"))]
        else:
            names = _public_names(module)
        for name in names:
            scope.names.setdefault(name, ImportRef(module, name, node))

    # -- functions -----------------------------------------------------------
    def function(self, node: FunctionNode, scope: Scope, kind: Optional[str] = None,
                 name: Optional[str] = None) -> FuncInfo:
        name = name or getattr(node, "name", "<lambda>")
        module, parent = scope.module, scope.func
        if kind is None:
            kind = "method" if scope.kind == "class" else "nested" if parent else "function"
        prefix = scope.cls.qualname + "." if scope.cls else \
            parent.qualname + ".<locals>." if parent else ""
        shown = getattr(node, "shown_name", name)             # decorated methods
        func = FuncInfo(name, prefix + shown, cpp_ident(name), node, module, kind,
                        cls=scope.cls, parent=parent)
        node.func = func                                      # type: ignore[union-attr]
        if getattr(node, "type_params", None):
            func.type_params = [p.name for p in node.type_params]   # type: ignore[union-attr]
        inner = Scope("function", scope, module, func)
        func.scope = inner                                    # type: ignore[attr-defined]
        self.scopes.append(inner)
        for p in getattr(node, "type_params", None) or []:
            inner.names[p.name] = TypeAlias(p.name, None, inner)
        self._parameters(func, inner)
        found = Bindings([node.body] if isinstance(node, ast.Lambda) else node.body)
        func.is_coroutine = getattr(node, "is_coroutine", False)
        func.is_generator = found.is_generator or func.is_coroutine
        if func.is_generator:
            func.yield_var = Var(ANY) if func.is_coroutine else Var()
            func.gen_return_var = Var()
        for param in func.params:
            found.found.pop(param.name, None)
            if param.name in found.globals or param.name in found.nonlocals:
                raise TranslateError(f"'{param.name}' is a parameter and global", node, module.path)
        self._bind_all(found, inner)
        self.functions.append(func)
        if kind == "function":
            func.cpp_name = self.unique(module, func.cpp_name)
            key = name if name not in module.functions else func.cpp_name
            module.functions[key] = func
        if kind in ("function", "nested"):
            if isinstance(scope.names.get(name), VarInfo):    # one of several definitions
                func.decorated_as = scope.names[name]
                if kind == "nested":
                    func.cpp_name += f"_{len(self.functions)}"
            elif name not in scope.globals and name not in scope.nonlocals:
                scope.names[name] = func
            else:
                raise TranslateError(f"def of the global or nonlocal name '{name}'", node,
                                     module.path)
        elif kind == "method":
            scope.names[name] = func
        return func

    def _parameters(self, func: FuncInfo, scope: Scope) -> None:
        args = func.node.args
        positional = args.posonlyargs + args.args
        defaults: list[Optional[ast.expr]] = \
            [None] * (len(positional) - len(args.defaults)) + list(args.defaults)

        def add(a: ast.arg, kind: str, default: Optional[ast.expr] = None) -> None:
            info = self.variable(a.arg, a, scope, "param")
            info.assign_count = 1
            param = ParamInfo(a.arg, kind, info, default)
            param.annotation = a.annotation                   # type: ignore[attr-defined]
            param.positional_only = a in args.posonlyargs     # type: ignore[attr-defined]
            param.static_default = default is not None and not is_constant(default)
            func.params.append(param)

        for a, d in zip(positional, defaults):
            add(a, "pos", d)
        if args.vararg:
            add(args.vararg, "vararg")
        for a, d in zip(args.kwonlyargs, args.kw_defaults):
            add(a, "kwonly", d)
        if args.kwarg:
            add(args.kwarg, "kwarg")

    def take_self(self, func: FuncInfo) -> None:
        """The first parameter of a method is not an ordinary parameter."""
        if not func.params or func.params[0].kind != "pos":
            raise TranslateError(f"method '{func.name}' needs a self parameter", func.node,
                                 func.module.path)
        first = func.params.pop(0)
        func.self_name = first.name
        func.locals.pop(first.name, None)
        func.scope.names[first.name] = SelfMarker(func)       # type: ignore[attr-defined]

    # -- classes -------------------------------------------------------------
    def klass(self, node: ast.ClassDef, scope: Scope) -> ClassInfo:
        module = scope.module
        outer = scope.cls if scope.kind == "class" else None
        name = getattr(node, "class_name", node.name)         # private: __Inner
        if outer:
            cpp, qualname = f"{outer.cpp_name}_{name}", f"{outer.qualname}.{name}"
        elif scope.func:
            cpp = f"{scope.func.qualname}_{name}".replace(".<locals>.", "_").replace(".", "_")
            qualname = f"{scope.func.qualname}.<locals>.{name}"
        else:
            cpp, qualname = name, name
        cls = ClassInfo(name, self.unique(module, cpp_ident(cpp)), node, module)
        cls.qualname, cls.parent_func, cls.parent_class = qualname, scope.func, outer
        node.cls = cls                                        # type: ignore[attr-defined]
        inner = Scope("class", scope, module, scope.func, cls)
        cls.scope = inner                                     # type: ignore[attr-defined]
        for p in getattr(node, "type_params", None) or []:
            inner.names[p.name] = TypeAlias(p.name, None, inner)
        self.classes.append(cls)
        if outer:
            outer.nested[node.name] = cls
        else:
            key = node.name if scope.func is None else cls.cpp_name
            module.classes[key] = cls
        scope.names[node.name] = cls
        if any(k.arg != "metaclass" or not _is_abcmeta(k.value) for k in node.keywords):
            raise TranslateError("metaclasses and class keyword arguments are not supported",
                                 node, module.path)
        self._bind_all(Bindings(node.body), inner)
        return cls


class SelfMarker:
    """What the name `self` / `cls` is bound to in a method's scope."""

    def __init__(self, func: FuncInfo):
        self.func = func


def is_constant(node: ast.expr) -> bool:
    """Immutable and the same whenever evaluated?"""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp):
        return is_constant(node.operand)
    if isinstance(node, ast.Tuple):
        return all(is_constant(e) for e in node.elts)
    return False


def _is_abcmeta(node: ast.expr) -> bool:
    return (getattr(node, "id", None) or getattr(node, "attr", None)) == "ABCMeta"


def _is_overload(node: ast.AST) -> bool:
    if not isinstance(node, ast.FunctionDef):
        return False
    return any((getattr(d, "id", None) or getattr(d, "attr", None)) == "overload"
               for d in node.decorator_list)


def _location(sites: list[tuple[str, Any]]) -> Optional[ast.AST]:
    for _, node in sites:
        if isinstance(node, ast.AST) and hasattr(node, "lineno"):
            return node
        if isinstance(node, ImportRef):
            return node.node
    return None


def _public_names(module: ModuleInfo) -> list[str]:
    names = module.scope.names                                # type: ignore[attr-defined]
    for stmt in module.tree.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__"
                                                for t in stmt.targets):
            if isinstance(stmt.value, (ast.List, ast.Tuple)) and all(
                    isinstance(e, ast.Constant) for e in stmt.value.elts):
                return [e.value for e in stmt.value.elts]     # type: ignore[attr-defined]
            raise TranslateError("__all__ must be a literal list of names", stmt, module.path)
    return [n for n in names if not n.startswith("_")]


# --------------------------------------------------------------------------
# Type aliases: `Vector = list[float]`, `T = TypeVar("T")`, `Node = TreeNode`
# --------------------------------------------------------------------------
def settle_aliases(scope: Scope, lookup: Lookup) -> None:
    for name, stmt in scope.single.items():
        info = scope.names.get(name)
        if not isinstance(info, VarInfo):
            continue
        value = stmt.value                                    # type: ignore[attr-defined]
        annotation = getattr(stmt, "annotation", None)
        if value is None:
            continue
        replacement: Any = None
        if annotation is not None and is_special(lookup.static(annotation, scope), "TypeAlias"):
            replacement = TypeAlias(name, value, scope)
        elif isinstance(value, ast.Call):
            if is_special(lookup.static(value.func, scope), "TypeVar", "ParamSpec",
                          "TypeVarTuple"):
                replacement = TypeAlias(name, None, scope)
        elif isinstance(value, (ast.Name, ast.Attribute)):
            symbol = lookup.static(value, scope)
            if isinstance(symbol, (ClassInfo, StubClass)) or (
                    is_special(symbol) and symbol.module == "typing"):
                replacement = symbol
        elif is_type_expression(value, scope, lookup):
            replacement = TypeAlias(name, value, scope)
        if replacement is None:
            continue
        scope.names[name] = replacement
        stmt.skip = True                                      # type: ignore[attr-defined]
        if scope.func is None:
            scope.module.globals.pop(name, None)
        else:
            scope.func.locals.pop(name, None)


def is_type_expression(node: ast.expr, scope: Scope, lookup: Lookup) -> bool:
    if isinstance(node, ast.Subscript):
        symbol = lookup.static(node.value, scope)
        if isinstance(symbol, ClassInfo):                     # not `Color["RED"]`
            return any(isinstance(b, ast.Subscript) for b in symbol.node.bases) \
                or bool(getattr(symbol.node, "type_params", None))
        return isinstance(symbol, StubClass) \
            or getattr(symbol, "module", None) in ("typing", "collections.abc")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        def ok(side: ast.expr) -> bool:
            if isinstance(side, ast.Constant):
                return side.value is None
            if isinstance(side, (ast.Name, ast.Attribute)):
                return isinstance(lookup.static(side, scope), (ClassInfo, StubClass, TypeAlias))
            return is_type_expression(side, scope, lookup)
        return ok(node.left) and ok(node.right)
    return False
