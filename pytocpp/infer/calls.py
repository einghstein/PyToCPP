"""Calls: user functions, methods, constructors, and builtins handled by name."""
from __future__ import annotations

import ast
import sys
from typing import Any, Iterable, Optional, Union

from ..model import (
    DYNAMIC_CLASS, BoundArg, CallInfo, ClassInfo, FuncInfo, ParamInfo, PropertyInfo, StarItem,
    StubClass, StubFunc, StubValue, VarInfo,
)
from ..types import (
    ANY, BOOL, BOTTOM, INT, NONE, STR, ClassT, Con, FuncT, InstT, ModuleT, TupleT, Type, Var,
    type_of,
)
from ..stubs import find_stub_method
from .engine import REFERENCES, FuncRef, SpecialRef, StubRef
from .patterns import PAny
from .formats import Shape
from .symbols import is_special
from .stubcalls import Arg, StubCallMixin


_OF_ARRAYS = ("abs", "round", "divmod")
_DIRECT_DUNDERS = {f"__{n}__": n for n in ("round", "len", "str", "repr", "abs", "hash", "iter",
                                           "next", "int", "float", "bool")}

_OPERATOR_DUNDERS = {f"__{n}__" for n in (
    "getitem", "setitem", "delitem", "contains", "add", "iadd", "mul", "rmul", "imul", "mod", "or",
    "ior", "and", "iand", "xor", "ixor", "sub", "isub", "eq", "ne", "lt", "le", "gt", "ge")}


def _as_method(node: ast.expr) -> ast.expr:
    """An object with __call__ handed to the runtime goes as its bound method."""
    name = getattr(node, "as_method", None)
    if name is None:
        return node
    return ast.copy_location(ast.Attribute(node, name, ast.Load()), node)


class CallMixin(StubCallMixin):
    def x_Call(self, node: ast.Call) -> Type:
        node.call = CallInfo("dynamic")                       # type: ignore[attr-defined]
        if self.is_super(node):
            raise self.fail("super() is only supported as super().name", node)
        self.expand_stars(node)
        for k in node.keywords:
            if k.arg is None and self.is_mapping(self.expr(k.value)):
                k.value = self.whole_dict(k.value)
        direct = isinstance(node.func, ast.Attribute) and not self.is_super(node.func.value)
        if direct and node.func.attr in _DIRECT_DUNDERS:
            self.direct_dunder(node, node.func)
        elif direct and node.func.attr in _OPERATOR_DUNDERS \
                and isinstance(self.expr(node.func.value), (Con, TupleT)):
            raise self.fail(f"calling {node.func.attr}() of a builtin object is not supported", node,
                            "use the operator")
        node.func.called = True                               # type: ignore[attr-defined]
        callee = self.ref(node.func)
        if isinstance(callee, ClassT) and self.dict_cls in callee.cls.mro or isinstance(callee, StubRef) and (
                callee.funcs[0].name == "update" and self.dict_cls in getattr(callee.funcs[0].cls, "mro", ())):
            node.args = [self.pairs_of(a) for a in node.args]
        if isinstance(callee, FuncRef):
            t = self.call_function(node, callee)
            target = node.call.target if node.call.kind in ("func", "method", "super") else None   # type: ignore
            if isinstance(target, FuncInfo) and target.is_contextmanager and not getattr(node, "in_with", False):
                node.manager = True                           # type: ignore[attr-defined]
                return ANY                                    # an object, for a `with` somewhere else
            return t
        if isinstance(callee, ClassT):
            return self.construct(node, callee.cls)
        if isinstance(callee, StubRef):
            return self.call_stub_ref(node, callee)
        if isinstance(callee, SpecialRef):
            return self.call_special(node, callee.special.full, callee.special.name)
        return self.call_value(node, callee)

    def pairs_of(self, node: ast.expr) -> ast.expr:
        """An object with keys() that dict() or update() gets: they do not go through its __iter__."""
        t = self.expr(node.value if isinstance(node, ast.Starred) else node)
        if not isinstance(node, ast.Starred) and isinstance(t, InstT) and t.cls.container not in (None, "list"):
            reads = ("__iter__", "__getitem__") if t.cls.container == "OrderedDict" else ("__iter__",)
            plain = self.contents(node, t, *reads)
            if plain is not node:
                return plain
        if not isinstance(t, InstT) or t.cls.find_method("keys") is None or t.cls.find_method("__getitem__") is None:
            return node
        if t.cls.find_method("items") is None:
            raise self.fail("dict() of an object with keys() is supported only if it has items(), too", node)
        call = ast.copy_location(ast.Call(ast.copy_location(ast.Attribute(node, "items", ast.Load()), node), [], []),
                                 node)
        call.func.is_self = False                             # type: ignore[attr-defined]
        return call

    def direct_dunder(self, node: ast.Call, func: ast.Attribute) -> None:
        """`x.__round__(2)` on a built-in value is `round(x, 2)`."""
        t = self.ref(func.value)
        if t is BOTTOM or t is ANY or isinstance(t, (InstT, *REFERENCES)):
            return
        name = ast.copy_location(ast.Name(_DIRECT_DUNDERS[func.attr], ast.Load()), func)
        name.sym = self.lookup.member(self.registry.module("builtins"), name.id)   # type: ignore
        name.is_self = False                                  # type: ignore[attr-defined]
        node.func = name
        node.args = [func.value, *node.args]
        self.solver.changed = True

    # -- arguments -----------------------------------------------------------
    def expand_stars(self, node: ast.Call) -> None:
        """`f(*pair)` with a tuple of known length is `f(pair[0], pair[1])`."""
        for source, count in getattr(node, "star_counts", ()):
            t = self.expr(source)
            if not (isinstance(t, TupleT) and len(t.elems) == count):     # another length turned up since
                node.args, node.star_counts, node.stars_kept = node.stars_expanded, (), True   # type: ignore
                self.solver.changed = True
                return
        if not any(isinstance(a, ast.Starred) for a in node.args) or hasattr(node, "stars_kept"):
            return
        args: list[ast.expr] = []
        counts: list[tuple[ast.expr, int]] = []
        for place, a in enumerate(node.args):
            if isinstance(a, ast.Starred):
                t = self.expr(a.value)
                if isinstance(t, InstT) and t.cls.is_namedtuple:
                    count = len(t.cls.dataclass_fields)
                elif isinstance(t, TupleT):
                    count = len(t.elems)
                elif isinstance(a.value, (ast.Tuple, ast.List)):
                    args.extend(a.value.elts)
                    continue
                else:
                    if self.settling or t is not BOTTOM:
                        node.stars_kept = True                # type: ignore[attr-defined]
                    return
                if isinstance(t, TupleT):
                    counts.append((a.value, count))
                if isinstance(t, TupleT) and count and not isinstance(a.value, ast.Name) and self.star_first(node, place):
                    first: Optional[StarItem] = None
                    for i in range(count):                    # f(*g()): g() is called once, before the other arguments
                        item = StarItem(a.value, i, first, count, count, None, "")
                        first = first or item
                        args.append(item)                     # type: ignore[arg-type]
                    continue
                if not isinstance(a.value, ast.Name):
                    node.stars_kept = True                    # type: ignore[attr-defined]
                    return
                for i in range(count):
                    item = ast.Subscript(a.value, ast.Constant(i), ast.Load())
                    args.append(ast.fix_missing_locations(ast.copy_location(item, a)))
            else:
                args.append(a)
        node.stars_expanded = node.args                       # type: ignore[attr-defined]
        node.star_counts = counts                             # type: ignore[attr-defined]
        node.args = args
        self.solver.changed = True

    def star_first(self, node: ast.Call, place: int) -> bool:
        """Can argument ``place`` of a call of the program's own function be evaluated before everything else?"""
        func = node.func
        while isinstance(func, ast.Attribute):
            func = func.value
        if not isinstance(func, ast.Name) or not all(isinstance(a, ast.Constant) for a in node.args[:place]):
            return False
        node.func.called = True                               # type: ignore[attr-defined]
        callee = self.ref(node.func)
        return isinstance(callee, FuncRef) or isinstance(callee, ClassT) and isinstance(callee.cls, ClassInfo)

    def box_arguments(self, node: ast.Call) -> None:
        """Everything goes through py::Any."""
        for a in node.args:
            self.box(self.item_type(a))
        for k in node.keywords:
            self.box(self.expr(k.value))

    def stub_args(self, node: ast.Call, funcs: Iterable[StubFunc] = ()) -> list[Arg]:
        """The arguments of a call of one of ``funcs``: `**x` only where any keyword is taken."""
        spread = any(p.kind == "kwarg" for f in funcs if f.name != "format" for p in f.params)
        out = []
        node.args = [_as_method(a) for a in node.args]
        for k in node.keywords:
            k.value = _as_method(k.value)
        for a in node.args:
            if isinstance(a, ast.Starred):
                self.item_type(a)
                out.append(Arg(a, a.ty, starred=True))        # type: ignore[attr-defined]
            else:
                out.append(Arg(a, self.ref(a)))
        for i, k in enumerate(node.keywords):
            if k.arg is None and not spread:
                raise self.fail("** arguments are not supported for functions of the C++ runtime",
                                node)
            out.append(Arg(k.value, self.ref(k.value), name=k.arg or f"**{i}"))
        return out

    def bind(self, node: ast.Call, params: list[ParamInfo], what: str,
             args: Optional[list[ast.expr]] = None) -> Optional[list[BoundArg]]:
        """One BoundArg per parameter; None when only a dynamic call can do it.

        Argument types flow into the parameters.
        """
        args = list(node.args) if args is None else args
        fixed = [p for p in params if p.kind == "pos"]
        vararg = next((p for p in params if p.kind == "vararg"), None)
        kwarg = next((p for p in params if p.kind == "kwarg"), None)
        bound: dict[str, BoundArg] = {}
        items: list[ast.expr] = []
        extra: list[tuple[Optional[str], ast.expr]] = []
        for a in args:
            if isinstance(a, ast.Starred) and len(bound) < len(fixed):
                return None
            if len(bound) < len(fixed) and not items:
                p = fixed[len(bound)]
                bound[p.name] = BoundArg(p, a, target=p.info.var)
            elif vararg is not None:
                items.append(a)
            elif isinstance(a, ast.Starred):
                return None
            else:
                return self.wrong_call(f"{what} takes {len(fixed)} positional arguments but "
                                       f"{len(args)} were given", node)
        for k in node.keywords:
            p = next((p for p in params if p.name == k.arg and p.kind in ("pos", "kwonly")
                      and not getattr(p, "positional_only", False)), None)
            if k.arg is None:
                if kwarg is None or any(q.name not in bound for q in params
                                        if q.kind in ("pos", "kwonly")):
                    return None
                extra.append((None, k.value))
            elif p is not None:
                if p.name in bound:
                    return self.wrong_call(f"{what} got multiple values for argument "
                                           f"'{k.arg}'", node)
                bound[p.name] = BoundArg(p, k.value, target=p.info.var)
            elif kwarg is not None:
                extra.append((k.arg, k.value))
            else:
                return self.wrong_call(f"{what} got an unexpected keyword argument "
                                       f"'{k.arg}'", node)
        out: list[BoundArg] = []
        for p in params:
            if p.kind in ("pos", "kwonly"):
                b = bound.get(p.name)
                if b is None:
                    if p.default is None:
                        return self.wrong_call(f"{what} is missing the argument '{p.name}'", node)
                    b = BoundArg(p, is_default=True, target=p.info.var)
                else:
                    self.flow(self.expr(b.expr), p.info.var)  # type: ignore[arg-type]
            elif p.kind == "vararg":
                b = BoundArg(p, items=items, target=p.info.var)
                slot = p.info.var.type
                for a in items:
                    t = self.item_type(a)
                    if isinstance(slot, Con):
                        self.flow(t, slot.args[0])
            else:
                b = BoundArg(p, kw_items=extra, target=p.info.var)
                slot = p.info.var.type
                for name, value in extra:
                    t = self.expr(value)
                    if name is None:
                        args_of = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") \
                            else None                         # type: ignore[attr-defined]
                        t = args_of[1].type if args_of else ANY if t is ANY else BOTTOM
                    if isinstance(slot, Con):
                        self.flow(t, slot.args[1])
            out.append(b)
        return out

    def wrong_call(self, message: str, node: ast.Call) -> Optional[list[BoundArg]]:
        """Arguments that do not fit: a TypeError at run time if the program seems to
        expect one (inside `try`), otherwise reported now."""
        if self.in_try:
            return None
        self.error(message, node)
        return []

    def dynamic_function(self, node: ast.Call, func: FuncInfo, recv: Optional[ast.expr]) -> Type:
        """A call whose arguments are only matched to parameters at run time."""
        self.box_arguments(node)
        self.make_dynamic(func)
        if recv is not None:
            func.used_as_value = True
            return self.call_by_name(node, recv, func.name)
        node.func.ty = self.func_value(FuncRef(func))         # type: ignore[attr-defined]
        node.call = CallInfo("dynamic")                       # type: ignore[attr-defined]
        return ANY

    def call_by_name(self, node: ast.Call, recv: ast.expr, name: str) -> Type:
        self.box_arguments(node)
        self.box(recv.ty)                                     # type: ignore[attr-defined]
        node.call = CallInfo("dynamic_method", name, recv=recv)    # type: ignore[attr-defined]
        if name not in self.program.dynamic_methods:
            self.program.dynamic_methods.add(name)
            self.solver.changed = True
        return ANY

    def by_name(self, *names: str) -> None:
        """Methods the C++ runtime looks up by name."""
        for name in names:
            if name not in self.program.dynamic_methods or name not in self.program.runtime_names:
                self.program.dynamic_methods.add(name)
                self.program.runtime_names.add(name)
                self.solver.changed = True

    # -- user functions and methods ------------------------------------------
    def call_function(self, node: ast.Call, ref: FuncRef) -> Type:
        func = ref.func
        access = getattr(node.func, "access", None) if isinstance(node.func, ast.Attribute) else None
        node.func.ty = ANY                                    # type: ignore[attr-defined]
        if func.decorated_as is not None and access != "method":
            return self.call_value(node, func.decorated_as.var.type)
        recv: Optional[ast.expr] = None
        args = list(node.args)
        kind = "func"
        if access == "super":
            kind = "super"
        elif access == "method":
            recv = node.func.value                            # type: ignore[attr-defined]
            if ref.unbound is not None:                       # Base.method(obj, ...)
                if not args or isinstance(args[0], ast.Starred):
                    return self.error(f"{func.name}() needs an instance as first argument", node)
                recv, args = args[0], args[1:]
                self.expr(recv)
                in_class = self.current_method()
                own = getattr(recv, "is_self", False)
                kind = "super" if own and in_class is not None else "func"
            elif func.kind == "method":
                kind = "method"
            elif func.kind == "classmethod" and func.uses_cls and not isinstance(
                    recv.ty, ClassT) and recv.ty.cls.all_subclasses():   # type: ignore
                return self.error("calling a classmethod through an instance whose class has "
                                  "subclasses is not supported", node,
                                  "call it through the class")
            elif func.kind == "classmethod" and isinstance(recv.ty, InstT) and func.uses_cls \
                    and func.cls is not recv.ty.cls:          # type: ignore[attr-defined]
                func = self.cloner.for_class(self, func, recv.ty.cls)   # type: ignore
        if self.log_places:
            self._tell_place(node, func)
        bound = self.bind(node, func.params, f"{func.name}()", args)
        if bound is None:
            if kind == "super" or ref.unbound is not None:
                return self._matched_call(node, func, recv)
            return self.dynamic_function(node, func, recv if kind == "method" else None)
        call = CallInfo(kind, func, bound, recv)
        self._super_targets(node, call)
        node.call = call                                      # type: ignore[attr-defined]
        return func.ret.type

    def _super_targets(self, node: ast.Call, call: CallInfo) -> None:
        func: FuncInfo = call.target
        targets = getattr(node.func, "super_targets", []) if getattr(node.func, "access", "") == "super" else []
        call.targets = targets
        for other in targets:
            if other is not func:
                if [p.kind for p in other.params] != [p.kind for p in func.params]:
                    raise self.fail(f"super().{func.name}() reaches methods with different "
                                    f"parameters: {func.qualname} and {other.qualname}", node)
                for a, b in zip(func.params, other.params):
                    self.solver.unify(a.info.var, b.info.var)
                if func.name != "__init__":
                    self.solver.unify(func.ret, other.ret)

    def _matched_call(self, node: ast.Call, func: FuncInfo, recv: Optional[ast.expr]) -> Type:
        """super().f(*args, **options) and Base.f(self, **options): this very method is called,
        but which argument belongs to which parameter is only known at run time."""
        self.box_arguments(node)
        self.make_dynamic(func)
        call = CallInfo("matched", func, None, recv)
        self._super_targets(node, call)
        node.call = call                                      # type: ignore[attr-defined]
        return NONE if func.name == "__init__" else ANY

    def _tell_place(self, node: ast.Call, func: FuncInfo) -> None:
        """logging shows where it was called from, which C++ cannot find out: the call says so."""
        if func.module.name != "logging" or self.module.name == "logging" \
                or not func.params or func.params[-1].name != "_at" or any(k.arg == "_at" for k in node.keywords):
            return
        inside = self.func.name if self.func is not None else "<module>"
        text = f"{self.module.path}|{node.lineno}|{inside}"
        where = ast.copy_location(ast.Constant(text), node)
        node.keywords.append(ast.copy_location(ast.keyword("_at", where), node))

    def call_value(self, node: ast.Call, t: Type) -> Type:
        """Call whatever a variable, field or expression holds."""
        if self.pending(t):
            self.box_or_wait(node)
            return BOTTOM
        if isinstance(t, FuncT):
            simple = not node.keywords and not any(isinstance(a, ast.Starred) for a in node.args)
            if simple and len(node.args) == len(t.params):
                args = []
                for a, p in zip(node.args, t.params):
                    self.flow(self.expr(a), p)
                    args.append(BoundArg(None, a, target=p))
                node.call = CallInfo("value", None, args)     # type: ignore[attr-defined]
                return t.ret.type
            self.box(t)
        elif isinstance(t, InstT):
            func = self.dunder(t, "__call__")
            if isinstance(func, FuncInfo):
                bound = self.bind(node, func.params, f"{t.cls.name}()")
                if bound is not None:
                    node.call = CallInfo("method", func, bound, node.func)   # type: ignore
                    return func.ret.type
                self.make_dynamic(func)
            elif func is None:
                return self.error(f"'{t.cls.name}' object is not callable", node)
            self.box(t)
        elif isinstance(t, Con) and find_stub_method(t.cls, "__call__") is not None:     # np.float64(3)
            node.func = ast.copy_location(ast.Attribute(node.func, "__call__", ast.Load()), node.func)
            return self.x_Call(node)
        elif t is not ANY and t is not NONE:                  # calling None raises when it runs
            return self.error(f"'{self.describe(t)}' object is not callable", node)
        self.box_arguments(node)
        if isinstance(node.func, ast.Attribute) \
                and getattr(node.func, "access", None) == "dynamic":
            return self.call_by_name(node, node.func.value, node.func.attr)
        node.call = CallInfo("dynamic")                       # type: ignore[attr-defined]
        return ANY

    def box_or_wait(self, node: ast.Call) -> None:
        """The callee is unknown so far: still look at the arguments."""
        for a in node.args:
            self.item_type(a)
        for k in node.keywords:
            self.expr(k.value)

    def keywords_as_dict(self, node: ast.Call) -> None:
        """`d.update(a=1)` is `d.update({"a": 1})`; Counter(a=2) likewise."""
        keys: list[Optional[ast.expr]] = []
        values = []
        first = int(getattr(getattr(node.func, "sym", None), "name", "") == "defaultdict")
        if len(node.args) > first:
            keys.append(None)
            values.append(node.args.pop())
        for k in node.keywords:
            keys.append(ast.copy_location(ast.Constant(k.arg), node) if k.arg else None)
            values.append(k.value)
        display = ast.copy_location(ast.Dict(keys, values), node)
        node.args.append(display)
        node.keywords = []

    # -- constructors ----------------------------------------------------------
    def construct(self, node: ast.Call, cls: Any) -> Type:
        node.func.ty = ClassT(cls)                            # type: ignore[attr-defined]
        if isinstance(cls, StubClass):
            return self._construct_stub(node, cls)
        if cls.is_enum:
            if len(node.args) != 1 or node.keywords:
                raise self.fail("creating enum classes at run time is not supported", node)
            self.expr(node.args[0])
            node.call = CallInfo("enum_ctor", cls, [BoundArg(None, node.args[0])])   # type: ignore
            return InstT(cls)
        if cls.is_protocol:
            return self.error(f"protocol '{cls.name}' cannot be instantiated", node)
        params = cls.ctor_params()
        has_init = cls.find_method("__init__") is not None or cls.is_dataclass or cls.is_namedtuple
        if not has_init and cls.stub_bases():
            stub = next((s for s in cls.stub_bases() if self.stub_init(s)), None)
            if stub is None:
                node.call = CallInfo("ctor", cls)             # type: ignore[attr-defined]
                return InstT(cls)
            _, binding, env = self.stub_construct(
                node, stub, self.stub_args(node, self.stub_init(stub)), "base ctor")
            call = self.make_call("ctor", cls, binding, env)
            node.call = call                                  # type: ignore[attr-defined]
            return InstT(cls)
        bound = self.bind(node, params, f"{cls.name}()")
        if bound is None:
            self.box_arguments(node)
            for p in params:
                self.open_param(p)
            self.box(InstT(cls))
            cls.used_as_value = True
            node.call = CallInfo("dynamic", cls)              # type: ignore[attr-defined]
            return ANY
        node.call = CallInfo("ctor", cls, bound)              # type: ignore[attr-defined]
        return InstT(cls)

    def _construct_stub(self, node: ast.Call, cls: StubClass) -> Type:
        if cls.name == "dict" and cls.module == "builtins" and len(node.args) == 1 and isinstance(node.args[0], ast.Starred):
            item = StarItem(node.args[0].value, 0, None, 0, 1, None, "dict")          # dict(*args, **options)
            item.default = ast.copy_location(ast.Dict([], []), item)
            node.args, self.solver.changed = [item], True
        if cls.name == "dict" and node.keywords and cls.module == "builtins":
            return self._dict_with_keywords(node, cls)
        if node.keywords and self.dict_cls in cls.mro:
            self.keywords_as_dict(node)
        init = self.stub_init(cls)
        if init and init[0].spreads:
            return self._spread_call(node, cls)
        t, binding, env = self.stub_construct(node, cls, self.stub_args(node, init))
        if cls.name == "Struct" and cls.module == "struct" and isinstance(t, Con):
            self.flow(self.unpacked(node), t.args[0])
        node.call = self.make_call("stub_ctor", cls, binding, env)   # type: ignore[attr-defined]
        return t

    def _dict_with_keywords(self, node: ast.Call, cls: StubClass) -> Type:
        """dict(a=1), dict(other, a=1)"""
        result = self.con(node, "dict", self.dict_cls, 2)
        for a in node.args:
            t = self.expr(a)
            args = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") else None  # type: ignore
            if args is not None:
                self.flow(args[0], result.args[0])
                self.flow(args[1], result.args[1])
            elif not self.pending(t):
                pair = self.elem_of(t, node, "pairs")
                if isinstance(pair, TupleT) and len(pair.elems) == 2:
                    self.flow(pair.elems[0], result.args[0])
                    self.flow(pair.elems[1], result.args[1])
                elif not self.pending(pair):
                    self.flow(ANY, result.args[0])
                    self.flow(ANY, result.args[1])
        self.flow(STR, result.args[0])
        for k in node.keywords:
            t = self.expr(k.value)
            if k.arg is None:
                args = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") else None  # type: ignore
                t = args[1].type if args else ANY if t is ANY else BOTTOM
            self.flow(t, result.args[1])
        node.call = CallInfo("special", "dict")               # type: ignore[attr-defined]
        return result

    def _spread_call(self, node: ast.Call, cls: StubClass) -> Type:
        """Thread(target=f, args=(1, 2)): the tuple's items are f's arguments."""
        func = self.stub_init(cls)[0]
        assert func.spreads is not None
        target_name, args_name = func.spreads
        args = self.stub_args(node)
        binding = self.bind_stub(func, args)
        if binding is None:
            return self.error(f"wrong arguments for {cls.name}()", node)
        given = {p.name: a for p, a in binding.pairs}
        target, items = given.get(target_name), given.get(args_name)
        spread = False
        if target is not None and "kwargs" not in given and (
                items is None or isinstance(items.type, TupleT) and isinstance(items.node, ast.Tuple)):
            types = [e.type for e in items.type.elems] if items is not None else []   # type: ignore
            if isinstance(target.type, FuncRef) and self._accepts_count(target.type, len(types)) \
                    or isinstance(target.type, FuncT) and len(target.type.params) == len(types):
                self.apply(node, target.type, types, "spread")
                target.node.ty = self.as_value(target.node, target.type) \
                    if isinstance(target.type, FuncRef) else target.type   # type: ignore
                spread = target.node.ty is not ANY            # type: ignore[union-attr]
        for name, a in given.items():
            if spread and name in (target_name, args_name):
                continue
            if self.pending(a.type) and name == target_name:
                continue
            self.match(self.pattern(func, next(p.ann for p in func.params if p.name == name)),
                       a.type, a.node, {}, ("spread", name))
        call = self.make_call("stub_ctor", cls, binding, {})
        call.spread = spread
        node.call = call                                      # type: ignore[attr-defined]
        return Con(cls)

    @staticmethod
    def _accepts_count(ref: FuncRef, n: int) -> bool:
        params = ref.func.params
        if ref.unbound is not None or any(p.kind != "pos" for p in params):
            return False
        return sum(p.default is None for p in params) <= n <= len(params)

    # -- the runtime -------------------------------------------------------------
    def call_stub_ref(self, node: ast.Call, ref: StubRef) -> Type:
        node.func.ty = ANY                                    # type: ignore[attr-defined]
        if ref.recv is None and ref.funcs[0].module.name == "builtins" and ref.funcs[0].name in _OF_ARRAYS \
                and node.args and not node.keywords and not isinstance(node.args[0], ast.Starred):
            first = self.expr(node.args[0])
            if isinstance(first, Con) and first.cls.elementwise:      # abs(a) of numpy gives an array
                method = ast.Attribute(node.args[0], f"_{ref.funcs[0].name}", ast.Load())
                node.func, node.args = ast.copy_location(method, node.func), node.args[1:]
                return self.x_Call(node)
        access = getattr(node.func, "access", None)
        if access == "super":
            return self._super_stub(node, ref)
        name = ref.funcs[0].name
        if name == "update" and node.keywords and self.is_con(ref.recv, "dict"):   # type: ignore
            self.keywords_as_dict(node)
        if ref.funcs[0].cls is not None and ref.unbound is not None and len(node.args) == 1 \
                and isinstance(node.args[0], ast.Starred):    # set.intersection(*sets)
            source = node.args[0].value
            first = StarItem(source, 0, None, 1, sys.maxsize, None, name)
            rest = ast.Starred(StarItem(source, StarItem.REST, first, 1, sys.maxsize, None, name), ast.Load())
            node.args = [first, ast.copy_location(rest, source)]
            node.stars_kept = True                            # type: ignore[attr-defined]
            self.solver.changed = True
        args = self.stub_args(node, ref.funcs)
        recv_node: Optional[ast.expr] = None
        recv = ref.recv
        kind = "stub_func"
        if ref.funcs[0].cls is not None:                      # also `dict.fromkeys`
            kind = "stub_method"
            recv_node = node.func.value                       # type: ignore[attr-defined]
            if ref.unbound is not None:                       # str.upper(s)
                if not args:
                    return self.error(f"{name}() needs an argument", node)
                recv_node, recv, args = args[0].node, self.expr(args[0].node), args[1:]  # type: ignore
                if self.pending(recv):
                    return BOTTOM
        if name == "zip" and any(a.starred for a in args):
            return self._zip_star(node)
        funcs = ref.funcs
        if funcs[0].module.name == "re" and any(self.is_con(a.type, "bytes", "bytearray") for a in args):
            raise self.fail("re works on str only, not on bytes", node,
                            "decode first: data.decode('latin-1') keeps every byte as one character, "
                            "and the flag re.ASCII makes \\w and \\b treat them as in bytes")
        if (name, funcs[0].module.name) in (("open", "builtins"), ("open", "pathlib"), ("makefile", "socket")):
            funcs = self.open_variant(node, funcs, ref.unbound is not None)
        if funcs[0].module.name == "matplotlib.pyplot" and name in ("subplots", "pie"):
            funcs = self.pyplot_variant(node, funcs)
        if name == "id" and kind == "stub_func" and args and isinstance(args[0].type, (FuncT, *REFERENCES)):
            raise self.fail("id() of a function or class is not supported", node,
                            "use a name or a number of your own as the key")
        found = self.stub_call(node, funcs, recv, args)
        if found is None:
            return BOTTOM
        binding, result, env = found
        node.call = self.make_call(kind, binding.func, binding, env, recv_node)   # type: ignore
        if funcs[0].module.name == "struct" and "unpack" in name and kind == "stub_func":
            self.flow(self.unpacked(node), env["R"])
        if name == "sum" and kind == "stub_func":
            result = self._sum(node, args, result)
        return result

    def _sum(self, node: ast.Call, args: list[Arg], result: Type) -> Type:
        """sum() of user objects adds them with their own `+`."""
        elem = self.elem_of(args[0].type, node, "sum elem") if args else BOTTOM
        if isinstance(elem, InstT):
            holder = self.memo(node, "sum holder", lambda: ast.BinOp(op=ast.Add()))
            start = args[1].type if len(args) > 1 else INT
            total = self.slot(node, "sum total")
            self.flow(self.binary(holder, ast.Add(), start, elem), total)
            if total.type is not BOTTOM:
                self.flow(self.binary(holder, ast.Add(), total.type, elem), total)
        return result

    def _zip_star(self, node: ast.Call) -> Type:
        if node.keywords:
            raise self.fail("zip() with * and strict= is not supported", node)
        if len(node.args) != 1:                               # zip(headers, *rows) is zip(*[headers, *rows])
            whole = ast.copy_location(ast.List(node.args, ast.Load()), node)
            node.args = [ast.copy_location(ast.Starred(whole, ast.Load()), node)]
            self.solver.changed = True
        star = node.args[0]
        row = self.item_type(star)
        items = self.con(node, "row", self.tuple_cls)
        if not self.pending(row):
            self.flow(self.elem_of(row, node, "rows"), items.args[0])
        result = self.memo(node, "zip", lambda: Con(self.iterator_cls, (Var(items),)))
        node.call = CallInfo("special", "zip_star", [BoundArg(None, star.value)])   # type: ignore
        return result

    def _super_stub(self, node: ast.Call, ref: StubRef) -> Type:
        if not ref.funcs:                                     # object.__init__
            self.box_or_wait(node)
            node.call = CallInfo("super_stub", None)          # type: ignore[attr-defined]
            return NONE
        found = self.stub_call(node, ref.funcs, ref.recv, self.stub_args(node, ref.funcs))
        if found is None:
            return BOTTOM
        binding, result, env = found
        node.call = self.make_call("super_stub", binding.func, binding, env)   # type: ignore
        return NONE if binding.func.name == "__init__" else result

    # -- builtins handled by name ---------------------------------------------------
    def call_special(self, node: ast.Call, full: str, name: str) -> Type:
        node.func.ty = ANY                                    # type: ignore[attr-defined]
        if full in ("functools.lru_cache", "functools.cache"):      # not as a decorator
            module = self.registry.module("functools")
            assert module is not None
            return self.call_stub_ref(node, StubRef(module.functions[f"_{name}"]))
        node.call = CallInfo("special", name)                 # type: ignore[attr-defined]
        handler = getattr(self, f"s_{name.strip('_')}", None)
        if handler is None:
            raise self.fail(f"calling {full} is not supported here", node)
        return handler(node)

    def _plain(self, node: ast.Call, count: tuple[int, ...]) -> None:
        name = ast.unparse(node.func)
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            raise self.fail(f"{name}() takes only plain arguments here", node)
        if len(node.args) not in count:
            raise self.fail(f"{name}() called with {len(node.args)} arguments", node)

    def _std_stream(self, node: ast.expr) -> Optional[str]:
        """'stdout' or 'stderr' for the streams of sys themselves."""
        symbol = getattr(node, "sym", None)
        if isinstance(node, ast.Attribute) and isinstance(getattr(node.value, "ty", None), ModuleT):
            symbol = self.lookup.member(node.value.ty.mod, node.attr)
        known = isinstance(symbol, StubValue) and symbol.module == "sys" and symbol.name in ("stdout", "stderr")
        return symbol.name if known else None

    def s_print(self, node: ast.Call) -> Type:
        for a in node.args:
            self.item_type(a)
        for k in node.keywords:
            if k.arg == "file":
                self.box(self.expr(k.value))
                k.value.std_stream = self._std_stream(k.value)   # type: ignore[attr-defined]
                if k.value.std_stream is None:                # type: ignore[attr-defined]
                    self.by_name("write", *(["flush"] if any(o.arg == "flush" for o in node.keywords) else []))
            elif k.arg in ("sep", "end", "flush"):
                self.expr(k.value)
            else:
                raise self.fail(f"print() has no option '{k.arg}'", node)
        return NONE

    def class_operand(self, node: ast.expr) -> list[Any]:
        """The classes named by the second argument of isinstance / except.

        DYNAMIC_CLASS stands for a variable that holds a class or a tuple of classes.
        """
        if isinstance(node, ast.Tuple):
            out = [c for e in node.elts for c in self.class_operand(e)]
            node.ty = ANY                                     # type: ignore[attr-defined]
            return out
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            node.ty = ANY                                     # type: ignore[attr-defined]
            node.op_call = None                               # type: ignore[attr-defined]
            return self.class_operand(node.left) + self.class_operand(node.right)
        if isinstance(node, ast.Constant) and node.value is None:
            node.ty = NONE                                    # type: ignore[attr-defined]
            return [None]
        t = self.ref(node)
        if isinstance(t, ClassT):
            return [t.cls]
        if isinstance(t, SpecialRef):
            return [t.special]
        if t is ANY or t is BOTTOM or self.made_by(t) is not None \
                or isinstance(t, Con) and t.cls.name == "ScalarType":                    # np.float64
            return [DYNAMIC_CLASS]
        raise self.fail(f"'{ast.unparse(node)}' is not a class known to the translator", node)

    def made_by(self, t: Type) -> Optional[Type]:
        """What the classes in a variable of type ``t`` make; None if ``t`` holds no classes."""
        if t is ANY or t is BOTTOM:
            return t
        if isinstance(t, FuncT):
            return type_of(t.ret)
        items = t.elems if isinstance(t, TupleT) else t.args \
            if isinstance(t, Con) and t.cls.name == "tuple" else ()
        made = [self.made_by(type_of(item)) for item in items]
        if not made or None in made:
            return None
        return made[0] if len(made) == 1 else BOTTOM if BOTTOM in made else ANY

    def _none_type(self, spec: ast.expr) -> ast.expr:
        """`type(None)` among the classes of isinstance() is None there."""
        if isinstance(spec, ast.Tuple):
            spec.elts = [self._none_type(e) for e in spec.elts]
        elif isinstance(spec, ast.BinOp):
            spec.left, spec.right = self._none_type(spec.left), self._none_type(spec.right)
        elif isinstance(spec, ast.Call) and len(spec.args) == 1 and isinstance(spec.args[0], ast.Constant) \
                and spec.args[0].value is None and is_special(getattr(spec.func, "sym", None), "type"):
            return ast.copy_location(ast.Constant(None), spec)
        return spec

    def s_isinstance(self, node: ast.Call) -> Type:
        self._plain(node, (2,))
        node.args[1] = self._none_type(node.args[1])
        self.comparable(node.args[0])
        node.classes = self.class_operand(node.args[1])       # type: ignore[attr-defined]
        if DYNAMIC_CLASS in node.classes:                     # type: ignore[attr-defined]
            self.box(self.expr(node.args[0]))
        for cls in node.classes:                              # type: ignore[attr-defined]
            if isinstance(cls, ClassInfo) and cls.is_protocol:
                self._protocol_test(node, cls)
        return BOOL

    def _protocol_test(self, node: ast.Call, cls: ClassInfo) -> None:
        """isinstance(x, SomeProtocol): has x all the members?"""
        if not any(getattr(d, "id", getattr(d, "attr", "")) == "runtime_checkable" for d in cls.node.decorator_list):
            raise self.fail(f"isinstance() with '{cls.name}' is a TypeError in Python: the protocol is not marked "
                            "@runtime_checkable", node)
        members = cls.protocol_members()
        if any(n.startswith("__") for n in members):
            raise self.fail(f"isinstance() with '{cls.name}' is not supported: it asks for a special method", node,
                            "use the class of collections.abc that asks for it, such as Sized or Iterable")
        self._open_attributes(self.expr(node.args[0]), frozenset(members))

    def s_issubclass(self, node: ast.Call) -> Type:
        self._plain(node, (2,))
        self.class_operand(node.args[0])
        node.classes = self.class_operand(node.args[1])       # type: ignore[attr-defined]
        return BOOL

    def s_type(self, node: ast.Call) -> Type:
        self._plain(node, (1,))
        t = self.expr(node.args[0])
        return BOTTOM if self.pending(t) else self.class_of(t, node)

    def s_vars(self, node: ast.Call) -> Type:
        """vars(x) and x.__dict__; see instance_dict.py"""
        shown = "__dict__" if getattr(node, "attribute", False) else "vars()"
        self._plain(node, (0, 1))
        if not node.args:
            raise self.fail("vars() without an argument is not supported: the C++ program has no "
                            "dictionary of its variables", node)
        t = self.expr(node.args[0])
        if self.pending(t):
            return BOTTOM
        if isinstance(t, ClassT) or isinstance(getattr(node.args[0], "sym", None), (ClassInfo, StubClass)):
            raise self.fail(f"{shown} of a class is not supported: classes are not run-time values in C++", node)
        if isinstance(t, FuncT):
            raise self.fail(f"{shown} of a function is not supported", node)
        reader = getattr(getattr(node.reader, "func", None), "sym", None)     # type: ignore[attr-defined]
        if not node.used_up or isinstance(reader, (FuncInfo, ClassInfo, VarInfo)):   # type: ignore[attr-defined]
            raise self.fail(f"{shown} is supported only where the dictionary is read at once, as in "
                            "print(vars(x)) or `for k, v in vars(x).items()`", node,
                            "write dict(vars(x)) for a copy, and setattr(x, name, value) to change x")
        self.box(t)
        for cls in self.program.classes:
            if isinstance(t, InstT) and t.cls not in cls.mro and cls not in t.cls.mro:
                continue
            if t is ANY and cls in self.reach() or isinstance(t, InstT):
                self.program.listed_classes.add(cls)
                known = self.program.open_attrs.setdefault(cls, set())
                if not set(cls.fields) <= known:
                    known |= set(cls.fields)
                    self.solver.changed = True
        return self.memo(node, "vars", lambda: Con(self.dict_cls, (Var(STR), Var(ANY))))

    def s_callable(self, node: ast.Call) -> Type:
        self._plain(node, (1,))
        self.expr(node.args[0])
        return BOOL

    def _attribute_names(self, node: ast.Call) -> Union[frozenset[str], list[Shape]]:
        """The names getattr / setattr can be called with, or what they look like."""
        name = node.args[1]
        self.expr(name)
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            return frozenset({name.value})
        info = getattr(name, "sym", None)
        found = self.one_of.get(info) or self.constant_loops.get(info) \
            if isinstance(info, VarInfo) else None
        if found is not None:
            return found
        shapes = self.shapes(name)
        return frozenset(s.start for s in shapes) if all(s.whole for s in shapes) else shapes

    def _open_attributes(self, t: Type, only: Union[frozenset[str], list[Shape]],
                         value: Optional[Type] = None) -> None:
        """getattr / setattr: the attributes with such names are reached dynamically."""
        if self.pending(t):
            return
        self.box(t)
        if isinstance(t, FuncT):                              # hasattr(C, "x") looks in the class itself
            for cls in self.program.value_classes:
                for c in cls.mro:
                    for name, info in () if c.is_stub else c.class_attrs.items():
                        if name in only if isinstance(only, frozenset) else any(s.fits(name) for s in only):
                            self.program.value_reads.add(name)
                            self.box(info.var.type)
            methods = {n for c in self.program.value_classes for n in c.methods}
            self.program.value_reads |= {n for n in methods if (
                n in only if isinstance(only, frozenset) else any(s.fits(n) for s in only))}
        for cls in self.program.classes:
            if isinstance(t, (InstT, Con)):                   # x is a t: only its relatives
                if t.cls not in cls.mro and cls not in getattr(t.cls, "mro", ()):
                    continue
            elif t is not ANY:
                continue
            names = set(only) if isinstance(only, frozenset) else {
                n for n in (*cls.fields, *cls.properties, *cls.class_attrs,
                            *(n for n in cls.methods if not n.startswith("__")))
                if any(shape.fits(n) for shape in only)}
            known = self.program.open_attrs.setdefault(cls, set())
            if not names <= known:
                known |= names
                self.solver.changed = True
            if value is not None and not self.pending(value) and cls in self.reach():
                for name in sorted(names):
                    if name in cls.class_attrs:
                        self.own_field(cls, name)
                    for table in (cls.fields, cls.class_attrs):
                        if name in table:
                            self.flow(value, table[name].var)
                    prop = cls.properties.get(name)
                    if prop is not None and prop.setter is not None:
                        self.flow(value, prop.setter.params[0].info.var)

    def s_getattr(self, node: ast.Call) -> Type:
        self._plain(node, (2, 3))
        t = self.expr(node.args[0])
        names = self._attribute_names(node)
        if len(node.args) == 3:
            self.box(self.expr(node.args[2]))
        self._open_attributes(t, names)
        return ANY

    def s_hasattr(self, node: ast.Call) -> Type:
        self._plain(node, (2,))
        t = self.expr(node.args[0])
        self._open_attributes(t, self._attribute_names(node))
        return BOOL

    def s_setattr(self, node: ast.Call) -> Type:
        self._plain(node, (3,))
        t = self.expr(node.args[0])
        value = self.expr(node.args[2])
        self.box(value)
        self._open_attributes(t, self._attribute_names(node), value)
        return NONE

    def s_exit(self, node: ast.Call) -> Type:
        self._plain(node, (0, 1))
        for a in node.args:
            self.box(self.expr(a))
        return NONE

    s_quit = s_exit

    def s_cast(self, node: ast.Call) -> Type:
        """typing.cast(T, x) is x."""
        self._plain(node, (2,))
        for n in ast.walk(node.args[0]):
            if isinstance(n, ast.expr):
                n.ty = NONE                                   # type: ignore[attr-defined]
        node.call.target = "typing_cast"                      # type: ignore[attr-defined]
        return self.expr(node.args[1])

    # functools.cache, namedtuple and dataclass helpers
    def s_cache_info(self, node: ast.Call) -> Type:
        self._plain(node, (0,))
        module = self.registry.module("functools")
        assert module is not None
        return Con(module.classes["CacheInfo"])

    def s_cache_clear(self, node: ast.Call) -> Type:
        self._plain(node, (0,))
        return NONE

    def _receiver(self, node: ast.Call) -> Type:
        assert isinstance(node.func, ast.Attribute)
        node.call.recv = node.func.value                      # type: ignore[attr-defined]
        return node.func.value.ty                             # type: ignore[attr-defined]

    def _changed_fields(self, node: ast.Call, cls: ClassInfo) -> None:
        params = {p.name: p for p in cls.dataclass_fields}
        bound = []
        for k in node.keywords:
            p = params.get(k.arg or "")
            if p is None:
                raise self.fail(f"'{cls.name}' has no field '{k.arg}'", node)
            if not p.init:
                raise self.fail(f"replace() cannot set '{k.arg}': it is declared with init=False", node)
            self.flow(self.expr(k.value), p.info.var)
            bound.append(BoundArg(p, k.value, target=p.info.var))
        node.call.args = bound                                # type: ignore[attr-defined]

    def s_replace(self, node: ast.Call) -> Type:
        """dataclasses.replace(obj, field=...) and namedtuple._replace(field=...)"""
        call: CallInfo = node.call                            # type: ignore[attr-defined]
        if isinstance(node.func, ast.Attribute) and node.func.attr == "_replace":
            t = self._receiver(node)
            call.target = "namedtuple_replace"
        else:
            if len(node.args) != 1:
                raise self.fail("replace() takes the object and keyword arguments", node)
            t = self.expr(node.args[0])
            call.target, call.recv = "dataclass_replace", node.args[0]
        if self.pending(t):
            return BOTTOM
        known = isinstance(t, InstT) and (t.cls.is_dataclass or t.cls.is_namedtuple)
        if call.target == "dataclass_replace" and (t is ANY or known and any(k.arg is None for k in node.keywords)):
            return self._replace_by_name(node, t)
        if not known:
            return self.error("replace() needs a dataclass instance of a known class", node)
        self._changed_fields(node, t.cls)
        for cls in t.cls.all_subclasses():                    # the copy is one of these, too
            if cls.is_dataclass:
                for p in cls.dataclass_fields:
                    self.box(p.info.var)
        return t

    def _replace_by_name(self, node: ast.Call, t: Type) -> Type:
        """replace(x, **changes), or replace(x, a=1) with x of any class: the object does it itself."""
        node.call.target = "dataclass_replace_by_name"        # type: ignore[attr-defined]
        for k in node.keywords:
            given = self.expr(k.value)
            if k.arg is not None:
                self.box(given)
        related = self.program.classes if t is ANY else [t.cls, *t.cls.all_subclasses()]    # type: ignore
        for cls in related:
            if cls.is_dataclass and t is not ANY and "__init__" in cls.methods:
                raise self.fail(f"replace() with ** is not supported for '{cls.name}', which has its own __init__", node)
            if cls.is_dataclass:                              # the copy gets them from dynamic values
                for p in cls.dataclass_fields:
                    self.box(p.info.var)
        self.box(t)
        return t

    def _as_container(self, node: ast.Call, kind: str) -> Type:
        call: CallInfo = node.call                            # type: ignore[attr-defined]
        if node.args:
            self._plain(node, (1,))
            t, call.recv = self.expr(node.args[0]), node.args[0]
            call.target = f"dataclass_{kind}"
        else:
            t = self._receiver(node)
            call.target = f"namedtuple_{kind}"
        if self.pending(t):
            return BOTTOM
        whichever = kind == "asdict" and t is ANY             # the object itself knows how
        if not whichever and (not isinstance(t, InstT) or not (t.cls.is_dataclass or t.cls.is_namedtuple)):
            return self.error(f"{kind}() needs a dataclass instance of a known class", node)
        if kind == "asdict":
            classes = [c for c in self.program.classes if c.is_dataclass] if whichever \
                else [t.cls, *t.cls.all_subclasses()]         # type: ignore[attr-defined]
            for p in dict.fromkeys(p for c in classes for p in c.dataclass_fields):
                # Lists and dicts are copied by the generated helper, whatever they hold;
                # boxing them here would make every use of the field dynamic.
                if p.info.var.type is not BOTTOM and not (self.is_con(p.info.var.type, "list")
                        or self.is_con(p.info.var.type, "dict")):
                    self.box(p.info.var)
            # A subclass with more fields does it by itself and gives a dynamic dict.
            key = ANY if whichever or t.cls.is_dataclass and t.cls.subclasses_add_fields() else STR   # type: ignore
            return self.memo(node, "asdict", lambda: Con(self.dict_cls, (Var(key), Var(ANY))))
        return self.memo(node, "astuple", lambda: TupleT(tuple(
            p.info.var for p in t.cls.stored_fields)))

    def s_asdict(self, node: ast.Call) -> Type:
        return self._as_container(node, "asdict")

    def s_fields(self, node: ast.Call) -> Type:
        """fields(x) of a dataclass or an instance of one"""
        self._plain(node, (1,))
        call: CallInfo = node.call                            # type: ignore[attr-defined]
        t = self.ref(node.args[0])
        call.target, call.recv = "dataclass_fields", node.args[0]
        if self.pending(t):
            return BOTTOM
        if t is ANY or isinstance(t, InstT) and not t.cls.is_dataclass:    # the object itself knows them, or TypeError
            self.box(t)
            call.target = "dataclass_fields_of"
        elif not isinstance(t, (InstT, ClassT)) or not getattr(t.cls, "is_dataclass", False):
            return self.error("fields() needs a dataclass that is known when translating", node)
        item = Con(self.registry.module("dataclasses").classes["Field"])       # type: ignore[union-attr]
        return self.memo(node, "fields", lambda: Con(self.registry.cls("tuple"), (Var(item),)))

    def s_is_dataclass(self, node: ast.Call) -> Type:
        self._plain(node, (1,))
        call: CallInfo = node.call                            # type: ignore[attr-defined]
        t = self.ref(node.args[0])
        call.target, call.recv = "dataclass_is", node.args[0]
        if isinstance(t, REFERENCES) and not isinstance(t, ClassT):
            self.expr(node.args[0])
        elif isinstance(t, InstT) and t.cls.all_subclasses():
            self.box(t)
        return BOOL

    def s_astuple(self, node: ast.Call) -> Type:
        return self._as_container(node, "astuple")

    def s_make(self, node: ast.Call) -> Type:
        self._plain(node, (1,))
        base = self._receiver(node)
        t = self.expr(node.args[0])
        assert isinstance(base, ClassT)
        node.call.target = "namedtuple_make"                  # type: ignore[attr-defined]
        item = self.elem_of(t, node, "make")
        for p in base.cls.dataclass_fields:
            self.flow(item, p.info.var)
        return InstT(base.cls)


__all__ = ["CallMixin", "PAny", "FuncT", "PropertyInfo", "VarInfo", "REFERENCES"]
