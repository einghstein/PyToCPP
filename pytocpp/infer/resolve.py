"""Phase 2: decide what every name means, and record how closures use variables.

Sets ``Name.sym`` / ``.is_self``, creates the scopes of lambdas, comprehensions
and exception handlers, replaces `operator.add` and friends by the lambda they
stand for, and rejects syntax the translator does not support.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Optional

from ..errors import TranslateError
from ..model import ClassInfo, FuncInfo, ModuleInfo, Special, StubClass, StubFunc, StubModule, VarInfo
from ..names import cpp_ident
from ..types import Var
from .classes import classify_function
from .declare import COMPREHENSIONS, Declarer, SelfMarker, is_constant
from .imports import hidden_module
from .symbols import Lookup, Scope, UNSUPPORTED_BUILTINS

# Functions that are finished with their callable / generator argument when they return.
EAGER = set("""sum any all min max sorted list tuple set frozenset dict len reduce nlargest nsmallest
Counter deque OrderedDict fsum prod mean median print join extend update union sort heapify
statistics difference intersection isdisjoint issubset issuperset insort bisect_left bisect_right
bisect insort_left insort_right""".split())


@dataclass(eq=False)
class Site:
    """Where something happens in a function, for the late-binding rule."""

    order: int
    loops: tuple[int, ...]
    func: Optional[FuncInfo]


@dataclass(eq=False)
class LazyGenerator:
    """A generator expression that may run later than where it is written."""

    node: ast.GeneratorExp
    site: Site
    captures: list[VarInfo] = field(default_factory=list)


class Resolver(ast.NodeTransformer):
    def __init__(self, lookup: Lookup, declarer: Declarer):
        self.lookup = lookup
        self.declarer = declarer
        self.scope: Scope = None                              # type: ignore[assignment]
        self.order = 0
        self.loops: tuple[int, ...] = ()
        self.lazy: list[LazyGenerator] = []
        self.active_lazy: list[LazyGenerator] = []
        self.reads: dict[FuncInfo, list[VarInfo]] = {}
        self.in_try = 0                                       # `try` bodies with handlers
        self.value_calls: list[tuple[int, str]] = []          # arguments, attribute name or ""

    # -- entry points --------------------------------------------------------
    def module(self, module: ModuleInfo) -> None:
        self.scope = module.scope                             # type: ignore[attr-defined]
        self._statements(module.tree.body)

    def function(self, func: FuncInfo) -> None:
        """The body of ``func``; its decorators and defaults belong to the outside."""
        saved = self.scope, self.loops, self.active_lazy, self.in_try
        self.scope, self.loops, self.active_lazy, self.in_try = func.scope, (), [], 0   # type: ignore
        for param in func.params:
            param.info.bindings.append(self.site())           # type: ignore[attr-defined]
        if isinstance(func.node, ast.Lambda):
            func.node.body = self.visit(func.node.body)
        else:
            self._statements(func.node.body)
        self.scope, self.loops, self.active_lazy, self.in_try = saved

    def _statements(self, body: list[ast.stmt]) -> None:
        for i, stmt in enumerate(body):
            body[i] = self.visit(stmt)

    def site(self) -> Site:
        self.order += 1
        return Site(self.order, self.loops, self.scope.func)

    def fail(self, message: str, node: ast.AST, hint: Optional[str] = None) -> TranslateError:
        return TranslateError(message, node, self.scope.module.path, hint)

    # -- names ---------------------------------------------------------------
    def visit_Name(self, node: ast.Name) -> ast.expr:
        return self.name(node, callee=False)

    def name(self, node: ast.Name, callee: bool, eager: bool = False) -> ast.expr:
        symbol = self.lookup.find(node.id, self.scope)
        node.is_self = False                                  # type: ignore[attr-defined]
        node.sym = symbol                                     # type: ignore[attr-defined]
        if symbol is None:
            if node.id == "__class__":
                raise self.fail("__class__ is not supported here; use type(self)", node)
            reason = UNSUPPORTED_BUILTINS.get(node.id)
            if reason:
                raise self.fail(f"'{node.id}' is not supported: {reason}", node)
            if not self.in_try or not isinstance(node.ctx, ast.Load):
                raise self.fail(f"name '{node.id}' is not defined", node)
            return self._undefined(node)
        if isinstance(symbol, SelfMarker):
            self._self(node, symbol)
        elif isinstance(symbol, VarInfo):
            self._variable(node, symbol)
        elif not isinstance(node.ctx, ast.Load):
            raise self.fail(f"cannot rebind '{node.id}', which names a function, class or module",
                            node)
        elif isinstance(symbol, FuncInfo):
            self._function(node, symbol, callee, eager)
        elif isinstance(symbol, list) and symbol[0].expands and not callee:
            return self._expand(symbol[0], node)
        return node

    def _undefined(self, node: ast.Name) -> ast.expr:
        """Inside `try` an unknown name raises NameError at run time, as in Python: it
        becomes a call of a function that does nothing else."""
        top = self.scope.module_scope()
        func = top.names.get("_undefined_name")
        if func is None:
            tree = ast.parse("def _undefined_name(name: str):\n"
                             "    raise NameError(f\"name '{name}' is not defined\")")
            define = tree.body[0]
            assert isinstance(define, ast.FunctionDef)
            for n in ast.walk(define):
                if hasattr(n, "lineno"):
                    ast.copy_location(n, node)
            func = self.declarer.function(define, top)
            classify_function(func, top, self.lookup, self.declarer)
            top.module.tree.body.append(define)
            saved, self.scope = self.scope, top
            self.visit(define)
            self.scope = saved
        call = ast.Call(ast.Name("_undefined_name", ast.Load()), [ast.Constant(node.id)], [])
        for n in ast.walk(call):
            if isinstance(n, ast.expr):
                ast.copy_location(n, node)
        return self.visit(call)

    def _self(self, node: ast.Name, marker: SelfMarker) -> None:
        if not isinstance(node.ctx, ast.Load):
            raise self.fail(f"assigning to '{node.id}' in a method is not supported", node)
        node.is_self = True                                   # type: ignore[attr-defined]
        node.sym = None                                       # type: ignore[attr-defined]
        node.method = marker.func                             # type: ignore[attr-defined]
        marker.func.uses_cls |= marker.func.kind == "classmethod"
        func = self.scope.func
        while func is not None and func is not marker.func:
            func.captures_self = True
            func = func.parent

    def _variable(self, node: ast.expr, info: VarInfo, bind: Optional[bool] = None) -> None:
        if bind is None:
            bind = not isinstance(node.ctx, ast.Load)         # type: ignore[attr-defined]
        if bind:
            info.assign_count += 1
            info.bindings.append(self.site())                 # type: ignore[attr-defined]
            info.remote |= info.kind == "global" and self.scope.func is not None
        func = self.scope.func
        for lazy in self.active_lazy:
            if info.owner is lazy.site.func and info.kind != "global" \
                    and info not in lazy.captures and not info.is_comp:
                lazy.captures.append(info)
        if func is None or info.owner is func:
            return
        if not isinstance(info.owner, FuncInfo) and not (info.is_comp or info.is_handler):
            return                                            # a module variable
        info.captured = True
        while func is not None and func is not info.owner:
            if func.kind not in ("nested", "lambda"):
                raise self.fail(f"a class inside a function uses the function's variable "
                                f"'{info.name}'", node,
                                "pass the value to the constructor instead")
            if info not in func.captures:
                func.captures.append(info)
            func = func.parent

    def _function(self, node: ast.Name, func: FuncInfo, callee: bool, eager: bool) -> None:
        if not callee:
            func.used_as_value = True
        if func.kind != "nested":
            return
        if not callee and not eager:
            func.escapes = True
        here = self.scope.func
        while here is not None and here is not func.parent:
            if here is func:
                func.is_recursive = True
            elif func not in here.captured_funcs:
                here.captured_funcs.append(func)
            here = here.parent

    def _expand(self, stub: StubFunc, node: ast.expr) -> ast.expr:
        """`operator.add` is exactly `lambda a, b: a + b`."""
        tree = ast.parse(stub.expands or "", mode="eval").body
        for n in ast.walk(tree):
            if hasattr(n, "lineno"):
                ast.copy_location(n, node)
        return self.visit(tree)

    # -- expressions ---------------------------------------------------------
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        symbol = self.lookup.static(node, self.scope) if isinstance(node.ctx, ast.Load) else None
        owner = self.lookup.static(node.value, self.scope)
        if node.attr in ("__name__", "__qualname__"):
            while isinstance(owner, FuncInfo) and isinstance(owner.wraps, ast.Name):
                wrapped = self.lookup.find(owner.wraps.id, self.scope)
                if wrapped is not self.lookup.find(owner.wraps.id, owner.scope.parent):  # type: ignore
                    raise TranslateError(f"'{owner.name}.{node.attr}' is not supported here: '{owner.wraps.id}' "
                                         "means something else in this function", node, self.scope.module.path)
                node.value = ast.copy_location(ast.Name(owner.wraps.id, ast.Load()), node.value)
                owner = wrapped                               # @wraps(f) gave it the name of f
        if isinstance(owner, list) and owner[0].cls is None:  # itertools.chain.from_iterable
            module = self.lookup.registry.module(owner[0].module.name)
            joined = f"{owner[0].name}_{node.attr}"
            if module is not None and joined in module.functions:
                node.value = ast.copy_location(hidden_module(self.scope, module), node.value)
                node.attr = joined
        node.value = self.visit(node.value)
        if isinstance(symbol, list) and symbol[0].expands and not getattr(node, "is_callee", False):
            return self._expand(symbol[0], node)
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Is, ast.IsNot)):
            sides = [self.lookup.static(e, self.scope) for e in (node.left, node.comparators[0])]
            if all(isinstance(s, (ModuleInfo, StubModule)) for s in sides):
                same = (sides[0] is sides[1]) == isinstance(node.ops[0], ast.Is)
                return ast.copy_location(ast.Constant(same), node)
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        callee = self.lookup.static(node.func, self.scope)
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", "")
        if name == "partial" and isinstance(callee, list) and callee[0].module.name == "functools":
            made = self._partial(node)
            if made is not None:
                return self.visit(made)
        if name in ("max", "min") and isinstance(callee, list) and callee[0].module.name == "builtins" \
                and any(isinstance(a, ast.Starred) for a in node.args):
            self._several(node, name)
        if isinstance(callee, list) and callee[0].expands and not node.keywords and not any(
                isinstance(a, ast.Starred) for a in node.args):
            node.func = self._expand(callee[0], node.func)
        elif isinstance(node.func, ast.Name):
            node.func = self.name(node.func, callee=True)     # type: ignore[assignment]
        elif isinstance(node.func, ast.Lambda):
            node.func = self._lambda(node.func, escapes=False)
        else:
            node.func.is_callee = True                        # type: ignore[attr-defined]
            node.func = self.visit(node.func)
        if isinstance(callee, VarInfo) or callee is None:
            self.value_calls.append((len(node.args) + len(node.keywords),
                                     getattr(node.func, "attr", "")))
        eager = name in EAGER and not isinstance(callee, (FuncInfo, ClassInfo, VarInfo))
        node.args = [self._argument(a, eager) for a in node.args]
        for keyword in node.keywords:
            keyword.value = self._argument(keyword.value, eager)
        if isinstance(callee, list) and callee[0].expands_items and node.args \
                and not node.keywords and all(isinstance(a, ast.Constant) or is_constant(a)
                                              for a in node.args):
            return self._expand_items(callee[0], node)
        return node

    def _several(self, node: ast.Call, name: str) -> None:
        """`max(a, *more)` is `max([a, *more])`, but Python treats a single argument differently."""
        if any(k.arg == "default" for k in node.keywords):
            raise self.fail(f"{name}(*x, default=...) is not supported", node, f"write {name}(x, default=...)")
        values = ast.Call(ast.Name("_several_args", ast.Load()),
                          [ast.List(node.args, ast.Load()), ast.Constant(name)], [])
        for n in ast.walk(values):
            if isinstance(n, ast.expr) and not hasattr(n, "lineno"):
                ast.copy_location(n, node)
        node.args = [values]

    def _partial(self, node: ast.Call) -> Optional[ast.Lambda]:
        """`partial(int, base=2)` is `lambda x: int(x, base=2)`: a function of the library may
        take its arguments in several ways, so the call has to be written out."""
        if not node.args or any(isinstance(a, ast.Starred) for a in node.args) \
                or any(k.arg is None for k in node.keywords):
            return None
        target = self.lookup.static(node.args[0], self.scope)
        given, names = node.args[1:], {k.arg for k in node.keywords}
        values = [*given, *(k.value for k in node.keywords)]
        if not all(self._never_changes(a) for a in values):
            return None
        missing: list[str] = []
        star = False
        if isinstance(target, StubClass):
            target = target.methods.get("__init__") or []
        if isinstance(target, list) and target and target[0].module.name != "operator":
            fits = [f for f in target if names <= {p.name for p in f.params}]
            if not fits:
                return None
            star = any(p.kind == "vararg" for f in fits for p in f.params)
            missing = min(([p.name for p in f.params if p.kind == "pos" and p.default is None
                            and p.name not in names][len(given):] for f in fits), key=len)
        elif not isinstance(target, Special) or target.name not in ("print", "max", "min"):
            return None
        if getattr(target, "name", "") == "print":
            star = True
        elif getattr(node.args[0], "id", "") in ("max", "min"):
            star, missing = False, ["x"]
        if star:
            missing = ["rest"]
        if {n.id for v in values for n in ast.walk(v) if isinstance(n, ast.Name)} & set(missing):
            return None
        rest: list[ast.expr] = [ast.Name(name, ast.Load()) for name in missing]
        if star:
            rest = [ast.Starred(rest[0], ast.Load())]
        made = ast.parse(f"lambda {'*rest' if star else ', '.join(missing)}: 0", mode="eval").body
        made.body = ast.Call(node.args[0], [*given, *rest], node.keywords)   # type: ignore[attr-defined]
        for n in ast.walk(made):
            if not hasattr(n, "lineno") or n.lineno == 1 or n in (made, *rest):
                ast.copy_location(n, node)
        return ast.fix_missing_locations(made)                # type: ignore[return-value]

    def _never_changes(self, node: ast.expr) -> bool:
        """Is this the same value now and whenever the function runs?"""
        if is_constant(node):
            return True
        if isinstance(node, ast.Lambda):
            return not node.args.defaults and not node.args.kw_defaults
        if isinstance(node, ast.Call):                        # itemgetter(1)
            made = self.lookup.static(node.func, self.scope)
            return isinstance(made, list) and bool(made[0].expands_items) and not node.keywords \
                and all(is_constant(a) for a in node.args)
        symbol = self.lookup.static(node, self.scope)
        return isinstance(symbol, (ClassInfo, StubClass, FuncInfo, list)) or isinstance(symbol, VarInfo) \
            and symbol.kind == "param" and symbol.assign_count == 1

    def _argument(self, node: ast.expr, eager: bool) -> ast.expr:
        if isinstance(node, ast.Lambda):
            return self._lambda(node, escapes=not eager)
        if isinstance(node, ast.GeneratorExp):
            node.escapes = not eager                          # type: ignore[attr-defined]
        if isinstance(node, ast.Name) and eager:
            return self.name(node, callee=False, eager=True)
        return self.visit(node)

    def _expand_items(self, stub: StubFunc, node: ast.Call) -> ast.expr:
        template = (stub.expands_items or "").partition(":")
        texts = [a.value if isinstance(a, ast.Constant) and "." in template[2].replace("...", "")
                 and "[" not in template[2] else ast.unparse(a) for a in node.args]
        parts = [template[2].strip().replace("$", str(t)) for t in texts]
        body = parts[0] if len(parts) == 1 else "(" + ", ".join(parts) + ")"
        tree = ast.parse(f"{template[0]}: {body}", mode="eval").body
        for n in ast.walk(tree):
            if hasattr(n, "lineno"):
                ast.copy_location(n, node)
        return self.visit(tree)

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        return self._lambda(node, escapes=True)

    def _lambda(self, node: ast.Lambda, escapes: bool) -> ast.Lambda:
        self._defaults(node.args)
        func = self.declarer.function(node, self.scope, "lambda")
        func.escapes, func.used_as_value = escapes, True
        func.created = self.site()                            # type: ignore[attr-defined]
        self.function(func)
        return node

    def _defaults(self, args: ast.arguments) -> None:
        args.defaults = [self.visit(d) for d in args.defaults]
        args.kw_defaults = [d and self.visit(d) for d in args.kw_defaults]

    def visit_NamedExpr(self, node: ast.NamedExpr) -> ast.expr:
        node.value = self.visit(node.value)
        info = self.lookup.find(node.target.id, self._function_scope())
        node.target.sym = info                                # type: ignore[attr-defined]
        node.target.is_self = False                           # type: ignore[attr-defined]
        self._variable(node.target, info, bind=True)
        return node

    def _function_scope(self) -> Scope:
        scope = self.scope
        while scope.kind == "block" and scope.parent is not None:
            scope = scope.parent
        return scope

    # -- comprehensions ------------------------------------------------------
    def _comprehension(self, node: Any) -> ast.expr:
        first = node.generators[0]
        if len(node.generators) == 1:
            self._mro_names(first, node)
        first.iter = self.visit(first.iter)
        outer, loops = self.scope, self.loops
        if outer.kind == "class":
            raise self.fail("comprehensions in a class body are not supported", node,
                            "compute the value before the class or in a method")
        scope = Scope("block", outer, outer.module, outer.func)
        self.order += 1
        self.scope, self.loops = scope, loops + (self.order,)
        lazy = None
        if isinstance(node, ast.GeneratorExp):
            node.escapes = getattr(node, "escapes", True)     # type: ignore[attr-defined]
            lazy = LazyGenerator(node, Site(self.order, loops, outer.func))
            self.lazy.append(lazy)
            self.active_lazy = self.active_lazy + [lazy]
        for gen in node.generators:
            if gen.is_async:
                raise self.fail("async comprehensions are not supported", node)
            for n in ast.walk(gen.target):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) \
                        and n.id not in scope.names:
                    info = VarInfo(n.id, cpp_ident(n.id), "local", Var(), scope.owner, n,
                                   is_comp=True)
                    info.bindings = []                        # type: ignore[attr-defined]
                    scope.names[n.id] = info
        for i, gen in enumerate(node.generators):
            if i:
                gen.iter = self.visit(gen.iter)
            gen.target = self.visit(gen.target)
            gen.ifs = [self.visit(c) for c in gen.ifs]
        if isinstance(node, ast.DictComp):
            node.key, node.value = self.visit(node.key), self.visit(node.value)
        else:
            node.elt = self.visit(node.elt)
        node.scope = dict(scope.names)                        # type: ignore[attr-defined]
        if lazy is not None:
            node.captures = lazy.captures                     # type: ignore[attr-defined]
            self.active_lazy = self.active_lazy[:-1]
        self.scope, self.loops = outer, loops
        return node

    def _mro_names(self, gen: ast.comprehension, node: ast.AST) -> None:
        """`[c.__name__ for c in Kid.__mro__]`: classes are not values in C++, but their
        names are known now."""
        source = gen.iter.func if isinstance(gen.iter, ast.Call) else gen.iter
        if not isinstance(source, ast.Attribute) or source.attr not in ("__mro__", "mro") \
                or not isinstance(gen.target, ast.Name):
            return
        cls = self.lookup.static(source.value, self.scope)
        uses = [n for n in ast.walk(node) if isinstance(n, ast.Name) and n.id == gen.target.id
                and isinstance(n.ctx, ast.Load)]
        named = [n for n in ast.walk(node) if isinstance(n, ast.Attribute) and n.value in uses
                 and n.attr in ("__name__", "__qualname__")]
        if not isinstance(cls, ClassInfo) or len(uses) != len(named):
            return
        names: list[ast.expr] = [ast.copy_location(ast.Constant(c.name), gen.iter) for c in cls.mro]
        gen.iter = ast.copy_location(ast.Tuple(names, ast.Load()), gen.iter)

        class Plain(ast.NodeTransformer):
            def visit_Attribute(self, n: ast.Attribute) -> ast.expr:
                return n.value if n in named else self.generic_visit(n)   # type: ignore
        Plain().visit(node)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comprehension

    # -- statements ----------------------------------------------------------
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        self._defaults(node.args)
        func: Optional[FuncInfo] = getattr(node, "func", None)
        if func is None:                                      # @overload
            node.skip = True                                  # type: ignore[attr-defined]
            return node
        for param, default in zip([p for p in func.params if p.kind in ("pos",)][::-1],
                                  node.args.defaults[::-1]):
            param.default = default
        for param, default in zip([p for p in func.params if p.kind == "kwonly"],
                                  node.args.kw_defaults):
            param.default = default
        func.decorators = [d for d in node.decorator_list if d in
                           getattr(func, "user_decorators", [])]
        func.created = self.site()                            # type: ignore[attr-defined]
        if func.decorated_as is not None:
            func.used_as_value = True
            func.escapes = func.kind == "nested"
            func.decorated_as.assign_count += 1
            func.decorated_as.bindings.append(self.site())    # type: ignore[attr-defined]
        if func.is_generator and func.kind == "nested":
            func.escapes = True
        self.function(func)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.stmt:
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        cls: ClassInfo = node.cls                             # type: ignore[attr-defined]
        saved = self.scope
        self.scope = cls.scope                                # type: ignore[attr-defined]
        self._statements(node.body)
        self.scope = saved
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        if node.value is not None:
            node.value = self.visit(node.value)
        if node.value is None and isinstance(node.target, ast.Name):
            symbol = self.lookup.find(node.target.id, self.scope)   # a declaration, no binding
            node.target.sym = symbol                          # type: ignore[attr-defined]
            node.target.is_self = False                       # type: ignore[attr-defined]
        elif not getattr(node, "skip", False):
            node.target = self.visit(node.target)
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        if getattr(node, "skip", False):
            return node
        node.value = self.visit(node.value)
        node.targets = [self.visit(t) for t in node.targets]
        return node

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.stmt:
        node.target = self.visit(node.target)
        node.value = self.visit(node.value)
        return node

    def visit_TypeAlias(self, node: ast.TypeAlias) -> ast.stmt:
        return node

    def visit_If(self, node: ast.If) -> ast.stmt:
        const = node.const                                    # type: ignore[attr-defined]
        node.test = node.test if const is not None else self.visit(node.test)
        if const is not False:
            self._statements(node.body)
        if const is not True:
            self._statements(node.orelse)
        return node

    def _loop(self, node: Any) -> ast.stmt:
        saved = self.loops
        if isinstance(node, ast.For):
            node.iter = self.visit(node.iter)
        self.order += 1
        self.loops = saved + (self.order,)
        if isinstance(node, ast.For):
            node.target = self.visit(node.target)
        else:
            node.test = self.visit(node.test)
        self._statements(node.body)
        self.loops = saved
        self._statements(node.orelse)
        return node

    visit_For = visit_While = _loop

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.AST:
        if node.type is not None:
            node.type = self.visit(node.type)
        outer = self.scope
        node.info = None                                      # type: ignore[attr-defined]
        if node.name:
            info = VarInfo(node.name, cpp_ident(node.name), "local", Var(), outer.owner, node,
                           assign_count=1, is_handler=True)
            info.bindings = [self.site()]                     # type: ignore[attr-defined]
            node.info = info                                  # type: ignore[attr-defined]
            self.scope = Scope("block", outer, outer.module, outer.func, outer.cls,
                               {node.name: info})
        self._statements(node.body)
        self.scope = outer
        return node

    def visit_Try(self, node: ast.Try) -> ast.stmt:
        self.in_try += bool(node.handlers)
        self._statements(node.body)
        self.in_try -= bool(node.handlers)
        node.handlers = [self.visit(h) for h in node.handlers]
        self._statements(node.orelse)
        self._statements(node.finalbody)
        return node

    def visit_TryStar(self, node: ast.TryStar) -> ast.stmt:
        raise self.fail("except* is not supported", node)

    def _pattern(self, node: Any) -> ast.AST:
        name = node.rest if isinstance(node, ast.MatchMapping) else node.name
        node.info = None
        if name:
            info = self.lookup.find(name, self.scope)
            node.info = info
            self._variable(node, info, bind=True)
        return self.generic_visit(node)

    visit_MatchAs = visit_MatchStar = visit_MatchMapping = _pattern

    def visit_Yield(self, node: ast.Yield) -> ast.expr:
        if self.scope.func is None or self.scope.func.kind == "lambda" or self.active_lazy:
            raise self.fail("yield is only supported directly inside a function", node)
        return self.generic_visit(node)                       # type: ignore[return-value]

    visit_YieldFrom = visit_Yield

    def _unsupported(self, node: ast.AST) -> ast.AST:
        raise self.fail(f"{type(node).__name__} (async code) is not supported", node)

    visit_AsyncFunctionDef = visit_AsyncFor = visit_AsyncWith = visit_Await = _unsupported


# --------------------------------------------------------------------------
# Closures: escaping, cells
# --------------------------------------------------------------------------
def settle_closures(functions: list[FuncInfo], lazy: list[LazyGenerator]) -> None:
    """``escapes`` spreads to functions an escaping one needs; then find the cells."""
    changed = True
    while changed:
        changed = False
        for func in functions:
            if func.escapes:
                for used in func.captured_funcs:
                    if not used.escapes:
                        used.escapes = changed = True
    for func in functions:
        if func.escapes:
            for info in func.captures:
                creation = _creation_site(func, info)
                if creation is not None and _rebound_after(info, creation):
                    info.needs_cell = True
    for gen in lazy:
        if gen.node.escapes:                                  # type: ignore[attr-defined]
            for info in gen.captures:
                if _rebound_after(info, gen.site):
                    info.needs_cell = True


def settle_value_arities(classes: list[ClassInfo], calls: list[tuple[int, str]]) -> None:
    """How many arguments a class takes when it is stored in a variable and called later:
    as many as such calls in the program pass, if the constructor allows that."""
    methods = {name for cls in classes for name in cls.methods}
    counts = {n for n, attribute in calls if attribute not in methods}
    for cls in classes:
        least, most = cls.ctor_arity()
        if least < most:
            cls.value_arity = max([n for n in counts if least <= n <= most], default=least)


def _creation_site(func: FuncInfo, info: VarInfo) -> Optional[Site]:
    """Where, in the variable's own function, the closure holding ``func`` is made."""
    owner = info.owner if isinstance(info.owner, FuncInfo) else None
    while func.parent is not None and func.parent is not owner:
        func = func.parent
    return getattr(func, "created", None)


def _rebound_after(info: VarInfo, creation: Site) -> bool:
    owner = info.owner if isinstance(info.owner, FuncInfo) else None
    return any(b.func is not owner or b.order > creation.order
               or bool(set(b.loops) & set(creation.loops))
               for b in info.bindings)                        # type: ignore[attr-defined]


__all__ = ["Resolver", "settle_closures", "settle_value_arities", "Special", "COMPREHENSIONS"]
