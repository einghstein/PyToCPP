"""Calls into the runtime: overload choice and type variables (DESIGN.md section 6)."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from ..model import (
    BoundArg, CallInfo, ClassInfo, FuncInfo, StubClass, StubFunc, StarItem, StubParam,
)
from ..stubs import find_stub_method
from ..types import (
    ANY, BOOL, BOTTOM, FLOAT, INT, NONE, STR, ClassT, Con, FuncT, InstT, TupleT, Type, Var,
)
from .engine import REFERENCES, FuncRef, SpecialRef, StubRef
from .exprs import ExprMixin
from .formats import FormatMixin
from .patterns import (
    PAny, PCallable, PClass, PIterable, PMapping, PPrim, PSelf, PTuple, PUnion, PVar, Pattern,
)


def _identity(t: Type) -> Any:
    """The same for every pass: types without arguments, like bytes, are made anew each time."""
    return t.cls if isinstance(t, Con) and not t.args else t


_BINARY_MODE = re.compile(r"b\+?[rwax]\+?|[rwax]\+?b\+?")


def _constant_strings(node: ast.expr) -> Optional[list[str]]:
    """All values of `"rb"` or `"wb" if new else "ab"`; None if there may be others."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        yes, no = _constant_strings(node.body), _constant_strings(node.orelse)
        return None if yes is None or no is None else yes + no
    return None


@dataclass(eq=False)
class Arg:
    """An argument: its expression (None when the runtime makes the call) and type."""

    node: Optional[ast.expr]
    type: Type
    starred: bool = False
    name: Optional[str] = None


@dataclass(eq=False)
class StubBinding:
    func: StubFunc
    pairs: list[tuple[StubParam, Arg]] = field(default_factory=list)
    bound: list[BoundArg] = field(default_factory=list)
    star: bool = False


class StubCallMixin(FormatMixin, ExprMixin):
    # -- which stub class describes a type ------------------------------------
    def stub_class_of(self, t: Type) -> Optional[StubClass]:
        if isinstance(t, Con):
            return t.cls
        if isinstance(t, TupleT):
            return self.tuple_cls
        for prim, name in ((STR, "str"), (INT, "int"), (FLOAT, "float"), (BOOL, "int")):
            if t is prim:
                return self.registry.cls(name)
        if isinstance(t, InstT) and t.cls.stub_bases():
            return t.cls.stub_bases()[0]
        return None

    def stub_init(self, cls: StubClass) -> list[StubFunc]:
        found = find_stub_method(cls, "__init__")
        return found[1] if found is not None else []

    # -- binding arguments to parameters --------------------------------------
    def bind_stub(self, func: StubFunc, args: list[Arg]) -> Optional[StubBinding]:
        result = StubBinding(func)
        positional = [a for a in args if a.name is None]
        named = {a.name: a for a in args if a.name is not None}
        by_name: dict[str, BoundArg] = {}
        fixed = [p for p in func.params if p.kind == "pos"]
        vararg = next((p for p in func.params if p.kind == "vararg"), None)
        for p in fixed:
            if positional:
                a = positional.pop(0)
                if a.starred:
                    if vararg is None:
                        return None
                    positional.insert(0, a)
                    break
                result.pairs.append((p, a))
                by_name[p.name] = BoundArg(p, a.node)
        if positional:
            if vararg is None:
                return None
            for a in positional:
                result.pairs.append((vararg, a))
                result.star |= a.starred
        extra: list[tuple[Optional[str], Any]] = []
        kwarg = next((p for p in func.params if p.kind == "kwarg"), None)
        for name, a in named.items():
            p = next((p for p in func.params if p.name == name and p.kind in ("pos", "kwonly")), None)
            if p is None:
                if kwarg is None:
                    return None
                extra.append((None if name.startswith("**") else name, a.node))
                result.pairs.append((kwarg, a))
                continue
            if name in by_name:
                return None
            result.pairs.append((p, a))
            by_name[p.name] = BoundArg(p, a.node)
        for p in func.params:
            if p.kind in ("pos", "kwonly"):
                if p.name not in by_name:
                    if p.default is None and not (result.star and p.kind == "pos"):
                        return None
                    if result.star and p.kind == "pos" and p.default is None:
                        return None
                    by_name[p.name] = BoundArg(p, is_default=True)
                result.bound.append(by_name[p.name])
            elif p.kind == "vararg":
                items = [a.node for q, a in result.pairs if q is p and a.node is not None]
                result.bound.append(BoundArg(p, items=items))
            else:
                result.bound.append(BoundArg(p, kw_items=extra))
        return result

    # -- does an argument fit? -------------------------------------------------
    def accepts(self, p: Pattern, t: Type, level: int, node: Any = None) -> Optional[bool]:
        """True, False, or None while ``t`` is not known well enough.

        Level 0: exact; 1: int to float and the like; 2: an Any may be anything.
        """
        if isinstance(p, (PAny, PVar, PSelf)):
            return True
        if isinstance(p, PCallable):
            return self._accepts_callable(p, t, level)
        if isinstance(t, REFERENCES):
            if isinstance(p, PIterable) and isinstance(t, ClassT) and t.cls.is_enum:
                return True
            return False if not isinstance(p, PUnion) else any(
                self.accepts(m, t, level, node) for m in p.members)
        if t is BOTTOM:
            return None
        if isinstance(p, PUnion):
            found = [self.accepts(m, t, level, node) for m in p.members]
            return True if any(found) else None if None in found else False
        if t is ANY:  # sum(Iterable[Any]) comes before sum(Iterable[int])
            return level >= 2 or isinstance(p, PMapping) \
                or isinstance(p, PIterable) and isinstance(p.elem, (PAny, PVar))
        if isinstance(p, PPrim):
            if p.type is t:
                return True
            if t is NONE:
                return None if not self.settling and p.type is not NONE else level >= 2
            if p.type is INT and self.is_int_enum(t) or p.type is STR and self.is_str_enum(t):
                return True                                   # before an overload for Any
            if isinstance(t, Con) and t.cls.elementwise:      # a numpy number, or it raises when it runs
                return level >= (1 if p.type is FLOAT else 2) and p.type in (FLOAT, INT, BOOL)
            promoted = {FLOAT: (INT, BOOL), INT: (BOOL,)}.get(p.type, ())
            return level >= 1 and (any(t is x for x in promoted)
                                   or p.type is FLOAT and self.is_int_enum(t))
        if t is NONE:
            return None if not self.settling else level >= 2
        if self.wants_contents(p, t):
            return True
        if isinstance(p, PClass):
            if isinstance(t, TupleT):
                if p.cls is not self.tuple_cls:
                    return False
                found = [self.accepts(p.args[0], e.type, level) for e in t.elems]
                return False if False in found else None if None in found else True
            return isinstance(t, (Con, InstT)) and p.cls in t.cls.mro
        if isinstance(p, PTuple):
            if isinstance(t, TupleT):
                return len(t.elems) == len(p.elems) and all(
                    self.accepts(q, e.type, level) is not False for q, e in zip(p.elems, t.elems))
            return level >= 1 and self.is_con(t, "tuple")
        if isinstance(p, PMapping):
            return self.is_con(t, "dict")
        if isinstance(p, PIterable):
            if not self.is_iterable(t):
                return False
            if isinstance(p.elem, (PVar, PAny)):
                return True
            elems = [e.type for e in t.elems] if isinstance(t, TupleT) else \
                [self.elem_of(t, node or self._scratch, ("accepts", _identity(t)))]
            found = [self.accepts(p.elem, e, level, node) for e in elems]
            return False if False in found else None if None in found else True
        return False

    class _Scratch:
        pass

    _scratch = _Scratch()

    def is_iterable(self, t: Type) -> bool:
        if t is STR or isinstance(t, TupleT):
            return True
        if isinstance(t, Con):
            return any(n in c.methods for c in t.cls.mro for n in ("__iter__", "__getitem__"))
        if isinstance(t, InstT):
            return t.cls.is_namedtuple or any(
                self.dunder(t, n) is not None for n in ("__iter__", "__getitem__")) \
                or any(find_stub_method(s, "__iter__") for s in t.cls.stub_bases())
        return False

    def _accepts_callable(self, p: PCallable, t: Type, level: int) -> Optional[bool]:
        if t is BOTTOM:
            return None
        if t is ANY:
            return level >= 2
        if isinstance(t, (StubRef, ClassT, SpecialRef)):
            return True
        n = None if p.params is None else len(p.params)
        if isinstance(t, FuncRef):
            params = t.func.params
            fixed = [q for q in params if q.kind == "pos"]
            required = sum(q.default is None for q in fixed) + (t.unbound is not None)
            if any(q.kind == "kwonly" and q.default is None for q in params):
                return False
            most = len(fixed) + (t.unbound is not None)
            return n is None or required <= n and (
                n <= most or any(q.kind == "vararg" for q in params))
        if isinstance(t, FuncT):
            return n is None or n == len(t.params)
        if isinstance(t, InstT):
            return self.dunder(t, "__call__") is not None
        return False

    # -- choosing ----------------------------------------------------------------
    def choose(self, funcs: list[StubFunc], args: list[Arg], module_of: Any
               ) -> tuple[Optional[StubBinding], bool]:
        """(best binding or None, still pending?)"""
        candidates = [b for b in (self.bind_stub(f, args) for f in funcs) if b is not None]
        if len(candidates) <= 1:
            return (candidates[0] if candidates else None), False
        waiting = False
        for level in range(3):
            for b in candidates:
                verdicts = [self.accepts(self.pattern(b.func, p.ann), self.item_of(a), level, a.node)
                            for p, a in b.pairs]
                if False in verdicts:
                    continue
                if None in verdicts:
                    if not self.settling:
                        return None, True
                    waiting = True
                    continue
                return b, False
        return None, waiting

    def item_of(self, a: Arg) -> Type:
        return self.elem_of(a.type, a.node, "star") if a.starred else a.type

    def pattern(self, func: StubFunc, ann: Optional[ast.expr]) -> Pattern:
        return self.patterns.stub(ann, func.module) if ann is not None else PAny()   # type: ignore

    # -- the call itself ---------------------------------------------------------
    def open_variant(self, node: ast.Call, funcs: list[StubFunc], unbound: bool) -> list[StubFunc]:
        """open(), Path.open() and socket.makefile() give a text file, a binary file or, when only the
        running program knows the mode, an Any."""
        cls = funcs[0].cls
        place = (cls is None) + unbound
        modes = [k.value for k in node.keywords if k.arg == "mode"] + node.args[place:place + 1]
        if not modes and not any(isinstance(a, ast.Starred) for a in node.args):
            return funcs
        known = _constant_strings(modes[0]) if modes else None
        if known is None:
            kinds = {False, True} if self._names_binary_mode() else {False}
        else:
            kinds = {"b" in mode for mode in known}
        if kinds == {False}:
            return funcs
        name = funcs[0].name + ("_binary" if kinds == {True} else "_any")
        found = find_stub_method(cls, name) if cls is not None else None
        return found[1] if found is not None else self.registry.module("builtins").functions[name]   # type: ignore

    def pyplot_variant(self, node: ast.Call, funcs: list[StubFunc]) -> list[StubFunc]:
        """subplots() gives one Axes, a row or a grid of them, pie() two or three lists: what the call says decides."""
        given = {k.arg: k.value for k in node.keywords}
        name = funcs[0].name
        if name == "pie":
            if None in given or any(isinstance(a, ast.Starred) for a in node.args):
                raise self.fail("pie() with * or ** arguments is not supported", node, "write the arguments out")
            if "autopct" not in given and len(node.args) < 5:
                return funcs
            name = "pie_auto"
        else:
            sizes = [given.get(k, node.args[i] if i < len(node.args) else ast.Constant(1)) for i, k in enumerate(("nrows", "ncols"))]
            squeeze = given.get("squeeze", ast.Constant(True))
            if None in given or not isinstance(squeeze, ast.Constant):
                sizes = [node]
            if isinstance(squeeze, ast.Constant) and not squeeze.value:
                name = "subplots_grid"
            elif not all(isinstance(s, ast.Constant) and isinstance(s.value, int) for s in sizes):
                raise self.fail("the number of rows and columns of subplots() must be written as numbers", node,
                                "or pass squeeze=False: then the result is always a grid, axes[row][column]")
            else:
                name = ("subplots", "subplots_row", "subplots_grid")[sum(s.value > 1 for s in sizes)]   # type: ignore
        cls = funcs[0].cls
        found = find_stub_method(cls, name) if cls is not None else None
        return found[1] if found is not None else funcs[0].module.functions[name]   # type: ignore

    def _names_binary_mode(self) -> bool:
        """Does "rb" or the like appear anywhere in the program?"""
        found: Optional[bool] = getattr(self.program, "names_binary_mode", None)
        if found is None:
            found = any(isinstance(n, ast.Constant) and isinstance(n.value, str)
                        and _BINARY_MODE.fullmatch(n.value)
                        for module in self.program.modules for n in ast.walk(module.tree))
            self.program.names_binary_mode = found            # type: ignore[attr-defined]
        return found

    def stub_call(self, node: Any, funcs: list[StubFunc], recv: Optional[Type], args: list[Arg],
                  key: Any = "call", quiet: bool = False, fresh: Optional[Con] = None
                  ) -> Optional[tuple[StubBinding, Type, dict[str, Var]]]:
        """Pick an overload, flow the arguments and compute the result type.

        None while pending (or, with ``quiet``, when nothing fits).  ``fresh`` is the
        instance a constructor makes.
        """
        if any(a.starred for a in args) and isinstance(node, ast.Call) and self._star_items(node, funcs, args):
            return None
        binding, pending = self.choose(funcs, args, node)
        if binding is None:
            if not pending and not quiet:
                shown = ", ".join(("*" if a.starred else "") + (f"{a.name}=" if a.name else "")
                                  + repr(a.type) for a in args)
                name = funcs[0].name if funcs[0].name != "__init__" or funcs[0].cls is None \
                    else funcs[0].cls.name
                self.error(f"no version of {name}() accepts ({shown})", node)
            return None
        func = binding.func
        if isinstance(node, ast.Call) and self._pass_contents(node, binding):
            return None
        env = self.environment(node, func, recv if fresh is None else fresh, (key, id(func)))
        for param, arg in binding.pairs:
            self.match(self.pattern(func, param.ann), self.item_of(arg), arg.node or node,
                       env, (key, param.name))
        for b in binding.bound:
            if b.is_default and isinstance(b.param.default, ast.Constant) \
                    and b.param.default.value is None:
                p = self.pattern(func, b.param.ann)
                if isinstance(p, PVar) and p.name in env and len(func.type_vars) == 1:
                    self.flow(NONE, env[p.name])              # fillvalue: T = None
        self_type = recv if recv is not None else fresh
        result = self.instance_of(self.pattern(func, func.ret), env, node, (key, id(func)), self_type) \
            if func.ret is not None else NONE
        return binding, result, env

    def _pass_contents(self, node: ast.Call, binding: StubBinding) -> bool:
        """`json.dumps(config)` with a class based on dict gets its contents; True when it changed the call."""
        wanted = {id(a.node) for p, a in binding.pairs
                  if not a.starred and self.wants_contents(self.pattern(binding.func, p.ann), a.type)}
        if binding.func.module.name == "json":                # it reads values of any type as they are
            for _, a in binding.pairs:
                if self.holds_container(a.type, set()):
                    self.box(a.type)
        if not wanted:
            return False
        node.args = [self.contents(a, self.expr(a)) if id(a) in wanted else a for a in node.args]
        for k in node.keywords:
            if id(k.value) in wanted:
                k.value = self.contents(k.value, self.expr(k.value))
        self.solver.changed = True
        return True

    def _star_items(self, node: ast.Call, funcs: list[StubFunc], args: list[Arg]) -> bool:
        """`date(*parts)`: gives every parameter an item of its own; True when it changed the call
        or has to wait."""
        place = next(i for i, a in enumerate(args) if a.starred)
        if any(p.kind == "vararg" for f in funcs for p in f.params) or node.keywords \
                or place + 1 != len(args) or place + 1 != len(node.args):
            return False
        star = args[place]
        if star.type is BOTTOM and not self.settling:
            return True
        name = funcs[0].name if funcs[0].name != "__init__" or funcs[0].cls is None else funcs[0].cls.name
        value = node.args[place].value                        # type: ignore[attr-defined]
        if isinstance(star.type, TupleT):
            least = most = len(star.type.elems)
        else:
            limits = {(sum(p.kind == "pos" and p.default is None for p in f.params),
                       sum(p.kind == "pos" for p in f.params)) for f in funcs}
            if len(limits) > 1:
                raise self.fail(f"{name}() with * is supported only when the number of values is known", node,
                                "unpack them first: a, b = values")
            required, total = limits.pop()
            if place >= total:
                return False
            least, most = max(required - place, 0), total - place
        elem = self.elem_of(star.type, node, "star items") if least != most else BOTTOM
        items: list[ast.expr] = []
        params = [p for p in funcs[0].params if p.kind == "pos"][place:]
        for i in range(most):
            default = params[i].default if i >= least else None
            if i >= least and not (isinstance(default, ast.Constant) and self.accepts(
                    self.pattern(funcs[0], params[i].ann), elem, 2)):
                break
            first = items[0] if items else None
            items.append(StarItem(value, i, first, least, most, default, name))   # type: ignore[arg-type]
        for item in items:
            item.most = len(items)                            # type: ignore[attr-defined]
        if not items:
            return False
        node.args = [*node.args[:place], *items]
        self.solver.changed = True
        return True

    def x_StarItem(self, node: StarItem) -> Type:
        t = self.expr(node.source)
        if node.index == StarItem.REST:
            rest = self.con(node, "rest", self.registry.cls("list"))
            self.flow(self.elem_of(t, node), rest.args[0])
            return rest
        if isinstance(t, TupleT):
            return t.elems[node.index].type
        elem = self.elem_of(t, node)
        return elem if node.default is None else self.join(node, "item", elem, self.expr(node.default))

    def environment(self, node: Any, func: StubFunc, recv: Optional[Type],
                    key: Any) -> dict[str, Var]:
        """The slots of the type variables of one call."""
        own = self.memo(node, ("env", key), lambda: {v: Var() for v in func.type_vars})
        cls = func.cls
        if cls is None or not cls.type_params:
            return own
        args: Optional[tuple[Var, ...]] = None
        if isinstance(recv, Con):
            args = recv.cls.base_args(recv, cls)
        elif isinstance(recv, TupleT) and len(cls.type_params) == 1:
            item = self.slot(node, ("tuple item", key))
            for e in recv.elems:
                self.flow(e, item)
            args = (item,)
        if args is None:
            args = self.memo(node, ("class env", key), lambda: tuple(Var() for _ in cls.type_params))
        return {**own, **dict(zip(cls.type_params, args))}

    # -- arguments flow into patterns ----------------------------------------------
    def match(self, p: Pattern, t: Type, node: Any, env: dict[str, Var], key: Any) -> None:
        if isinstance(p, PCallable):
            self._match_callable(p, t, node, env, key)
            return
        if isinstance(t, REFERENCES):
            if isinstance(p, PIterable) and isinstance(t, ClassT) and t.cls.is_enum:
                self.match(p.elem, InstT(t.cls), node, env, (key, "e"))
                return
            if isinstance(p, PUnion) and any(isinstance(m, PCallable) for m in p.members):
                p = next(m for m in p.members if isinstance(m, PCallable))
                self._match_callable(p, t, node, env, key)
                return
            t = self.as_value(node, t)
            node.ty = t
        if t is BOTTOM:
            return
        if isinstance(p, PVar):
            if p.name in env and p.name != "Z":               # *args: Z keeps the type of every argument
                self.flow(t, env[p.name])
        elif isinstance(p, PAny):
            self.box(t)
        elif isinstance(p, PUnion):
            if t is NONE:
                return
            members = [m for m in p.members if not (isinstance(m, PPrim) and m.type is NONE)]
            chosen = next((m for level in range(3) for m in members
                           if self.accepts(m, t, level, node)), None)
            if chosen is not None:
                self.match(chosen, t, node, env, key)
            elif not self.pending(t):
                self._mismatch(t, node)
        elif isinstance(p, PClass):
            self._match_class(p, t, node, env, key)
        elif isinstance(p, PTuple):
            if isinstance(t, TupleT) and len(t.elems) == len(p.elems):
                for i, (q, e) in enumerate(zip(p.elems, t.elems)):
                    self.match(q, e.type, node, env, (key, i))
            elif t is not NONE:
                item = self.elem_of(t, node, (key, "pair"))
                for i, q in enumerate(p.elems):
                    self.match(q, item, node, env, (key, i))
        elif isinstance(p, PIterable):
            self.match(p.elem, self.elem_of(t, node, (key, "elem")), node, env, (key, "e"))
        elif isinstance(p, PMapping):
            args = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") else None  # type: ignore
            if args is not None:
                self.match(p.key, args[0].type, node, env, (key, "k"))
                self.match(p.value, args[1].type, node, env, (key, "v"))
            elif t is ANY:
                self.match(p.key, ANY, node, env, (key, "k"))
                self.match(p.value, ANY, node, env, (key, "v"))
        elif isinstance(p, PPrim) and self.final and not self.accepts(p, t, 2, node):
            self._mismatch(t, node)

    def _mismatch(self, t: Type, node: Any) -> None:
        self.error(f"argument of type '{self.describe(t)}' does not fit here", node)

    def _match_class(self, p: PClass, t: Type, node: Any, env: dict[str, Var], key: Any) -> None:
        if t is ANY or t is NONE:
            return
        if isinstance(t, TupleT) and p.cls is self.tuple_cls:
            if len({e.type.cls for e in t.elems if isinstance(e.type, InstT)}) > 1:
                # C++ holds the items of such a tuple as py::Any.
                for e in t.elems:
                    self.box(e.type)
                self.match(p.args[0], ANY, node, env, key)
                return
            for i, e in enumerate(t.elems):
                self.match(p.args[0], e.type, node, env, (key, i))
            return
        if not isinstance(t, (Con, InstT)) or p.cls not in t.cls.mro:
            if self.final:
                self._mismatch(t, node)
            return
        args = t.cls.base_args(t, p.cls) if isinstance(t, Con) else None
        for i, (q, v) in enumerate(zip(p.args, args or ())):
            if t.cls.covariant or p.cls.covariant:
                self.match(q, v.type, node, env, (key, i))
            elif isinstance(q, PVar) and q.name in env:
                self.solver.unify(env[q.name], v)
            elif isinstance(q, PAny):
                self.solver.set_any(v)
            elif isinstance(q, PPrim):
                self.flow(q.type, v)
            elif v.type is BOTTOM:
                self.flow(self.instance_of(q, env, node, (key, i)), v)
            else:
                self.match(q, v.type, node, env, (key, i))

    def _match_callable(self, p: PCallable, t: Type, node: Any, env: dict[str, Var],
                        key: Any) -> None:
        if t is NONE or t is BOTTOM:
            return
        if p.params is None:
            if isinstance(t, REFERENCES):
                t = self.as_value(node, t)
                node.ty = t
            self.box(t)
            if isinstance(t, FuncT):
                self.match(p.ret, t.ret.type, node, env, (key, "r"))
            elif t is ANY:
                self.match(p.ret, ANY, node, env, (key, "r"))
            return
        slots = tuple(self.slot_of(q, env, node, (key, "p", i)) for i, q in enumerate(p.params))
        if isinstance(t, ClassT) and not t.cls.is_stub and t.cls.value_arity != len(slots):
            least, most = t.cls.ctor_arity()
            if least <= len(slots) <= most:                   # defaultdict(Stats)
                t.cls.value_arity = len(slots)
        elif isinstance(t, InstT) and t.cls.find_method("__call__") and isinstance(node, ast.expr) \
                and not hasattr(node, "as_method"):
            node.as_method = "__call__"                       # see stub_args()
            self.solver.changed = True
        result = self.apply(node, t, [s.type for s in slots], (key, "apply"))
        ret = self.slot(node, (key, "result"))
        self.flow(result, ret)
        if result is not BOTTOM:
            self.match(p.ret, ret.type, node, env, (key, "r"))
        if isinstance(t, (StubRef, ClassT, SpecialRef)) and isinstance(node, ast.expr):
            node.ty = FuncT(slots, ret)                       # type: ignore[attr-defined]
        elif isinstance(t, FuncRef):
            node.ty = self.func_value(t)

    # -- patterns become types -------------------------------------------------------
    def slot_of(self, p: Pattern, env: dict[str, Var], node: Any, key: Any,
                self_type: Optional[Type] = None) -> Var:
        if isinstance(p, PVar) and p.name in env:
            return env[p.name]
        slot = self.slot(node, ("slot", key))
        self.flow(self.instance_of(p, env, node, key, self_type), slot)
        return slot

    def instance_of(self, p: Pattern, env: dict[str, Var], node: Any, key: Any = "ret",
                    self_type: Optional[Type] = None) -> Type:
        if isinstance(p, PPrim):
            return p.type
        if isinstance(p, PVar):
            return env[p.name].type if p.name in env else ANY
        if isinstance(p, PAny):
            return ANY
        if isinstance(p, PSelf):
            return self_type if self_type is not None else ANY
        if isinstance(p, PUnion):
            slot = self.slot(node, ("union", key))
            known = [self.instance_of(m, env, node, (key, i), self_type)
                     for i, m in enumerate(p.members)]
            if BOTTOM in known and not self.settling:
                return BOTTOM
            for t in known:
                self.flow(t, slot)
            return slot.type
        if isinstance(p, PClass):
            slots = tuple(self.slot_of(a, env, node, (key, i), self_type)
                          for i, a in enumerate(p.args))
            return self.memo(node, ("con", key, id(p), tuple(map(id, slots))), lambda: Con(p.cls, slots))
        if isinstance(p, PTuple):
            slots = tuple(self.slot_of(a, env, node, (key, i), self_type)
                          for i, a in enumerate(p.elems))
            return self.memo(node, ("tuple", key, id(p), tuple(map(id, slots))), lambda: TupleT(slots))
        if isinstance(p, PCallable) and p.params is not None:
            slots = tuple(self.slot_of(a, env, node, (key, i), self_type)
                          for i, a in enumerate(p.params))
            ret = self.slot_of(p.ret, env, node, (key, "r"), self_type)
            return self.memo(node, ("func", key, id(p), tuple(map(id, slots))),
                             lambda: FuncT(slots, ret))
        return ANY

    # -- calls made by the runtime or by operators -------------------------------------
    def stub_with_types(self, node: Any, funcs: list[StubFunc], recv: Optional[Type],
                        types: list[Type], key: Any = "op", quiet: bool = False) -> Optional[Type]:
        """Result of calling a runtime function with arguments of these types."""
        found = self.stub_call(node, funcs, recv, [Arg(None, t) for t in types],
                               (key, len(types)), quiet)
        if found is None:
            return None
        binding, result, _ = found
        node.value_stub = binding.func
        return result

    def apply(self, node: Any, t: Type, args: list[Type], key: Any = "apply") -> Type:
        """Something callable is called with arguments of these types."""
        if t is BOTTOM or t is NONE:
            return ANY if self.settling else BOTTOM
        if isinstance(t, FuncRef):
            return self._apply_user(t.func, args, node, t.unbound is not None)
        if isinstance(t, FuncT):
            if len(args) != len(t.params):
                return self.error(f"a function of {len(t.params)} arguments is called with "
                                  f"{len(args)}", node)
            for a, p in zip(args, t.params):
                self.flow(a, p)
            return t.ret.type
        if isinstance(t, StubRef):
            recv = t.recv
            if t.unbound is not None:
                if not args:
                    return self.error("missing self argument", node)
                recv, args = args[0], args[1:]
                if recv is BOTTOM:
                    return BOTTOM
            result = self.stub_with_types(node, t.funcs, recv, args, key)
            return BOTTOM if result is None else result
        if isinstance(t, ClassT):
            return self._apply_class(node, t.cls, args, key)
        if isinstance(t, SpecialRef):
            if t.special.name == "print":
                return NONE
            return self.error(f"'{t!r}' cannot be passed as a function", node)
        if isinstance(t, InstT):
            func = self.dunder(t, "__call__")
            if isinstance(func, FuncInfo):
                return self._apply_user(func, args, node)
        for a in args:
            self.box(a)
        self.box(t)
        return ANY if t is ANY or isinstance(t, InstT) else \
            self.error(f"'{self.describe(t)}' object is not callable", node)

    def _apply_user(self, func: FuncInfo, args: list[Type], node: Any, unbound: bool = False) -> Type:
        if unbound:
            args = args[1:]
        fixed = [p for p in func.params if p.kind == "pos"]
        rest = next((p for p in func.params if p.kind == "vararg"), None)
        required = sum(p.default is None for p in fixed)
        if len(args) < required or len(args) > len(fixed) and rest is None:
            return self.error(f"{func.name}() takes {len(fixed)} arguments but is called "
                              f"with {len(args)}", node)
        for p, a in zip(fixed, args):
            self.flow(a, p.info.var)
        if rest is not None and isinstance(rest.info.var.type, Con):
            for a in args[len(fixed):]:
                self.flow(a, rest.info.var.type.args[0])
        return func.ret.type

    def _apply_class(self, node: Any, cls: Any, args: list[Type], key: Any) -> Type:
        if isinstance(cls, ClassInfo):
            params = [p for p in cls.ctor_params() if p.kind == "pos"]
            if cls.is_enum:
                return InstT(cls)
            if len(args) > len(params) or any(p.default is None for p in params[len(args):]):
                if cls.stub_bases() and not params:
                    for a in args:
                        self.box(a)
                    return InstT(cls)
                return self.error(f"{cls.name}() cannot be called with {len(args)} arguments", node)
            for p, a in zip(params, args):
                self.flow(a, p.info.var)
            return InstT(cls)
        return self.stub_construct(node, cls, [Arg(None, a) for a in args], key)[0]

    def stub_construct(self, node: Any, cls: StubClass, args: list[Arg], key: Any = "ctor"
                       ) -> tuple[Type, Optional[StubBinding], dict[str, Var]]:
        """`cls(args)` for a runtime class: (type, binding, type variables)."""
        prim = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}.get(cls.name) \
            if cls.module == "builtins" else None
        if cls.is_object:
            return Con(cls), None, {}
        fresh = None
        if prim is None:
            fresh = self.memo(node, (key, "new", id(cls)),
                              lambda: Con(cls, tuple(Var() for _ in cls.type_params)))
        funcs = self.stub_init(cls)
        if not funcs:
            return self.error(f"'{cls.name}' cannot be created directly", node), None, {}
        found = self.stub_call(node, funcs, None, args, (key, id(cls)), fresh=fresh)
        if found is None:
            return (fresh or prim or BOTTOM), None, {}
        binding, _, env = found
        node.value_stub = binding.func
        if fresh is not None:
            args_of = fresh.cls.base_args(fresh, binding.func.cls) or ()   # type: ignore[arg-type]
            env = {**env, **dict(zip(cls.type_params, fresh.args)), **dict(
                zip(binding.func.cls.type_params, args_of))}   # type: ignore[union-attr]
            if cls.name == "tuple" and len(args) == 1 and isinstance(args[0].type, TupleT):
                return args[0].type, binding, env
            return fresh, binding, env
        return prim, binding, env                             # type: ignore[return-value]

    def stub_attr_type(self, node: Any, cls: StubClass, attr: tuple[StubClass, ast.expr],
                       base: Optional[Type]) -> Type:
        """Type of a plain attribute of a runtime object."""
        owner, ann = attr
        env: dict[str, Var] = {}
        if isinstance(base, Con):
            env = dict(zip(owner.type_params, base.cls.base_args(base, owner) or ()))
        module = self.registry.module(owner.module)
        return self.instance_of(self.patterns.stub(ann, module), env, node, ("attr", id(ann)), base)  # type: ignore

    def make_call(self, kind: str, target: Any, binding: Optional[StubBinding],
                  env: dict[str, Var], recv: Optional[ast.expr] = None) -> CallInfo:
        call = CallInfo(kind, target, recv=recv, type_args=dict(env))
        if binding is not None:
            call.stub, call.args, call.star = binding.func, binding.bound, binding.star
            for b in call.args:
                p = self.pattern(binding.func, b.param.ann)
                if isinstance(p, PVar) and p.name in env:
                    b.target = env[p.name]
        return call
