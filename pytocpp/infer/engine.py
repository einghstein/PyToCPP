"""The fixpoint engine: contexts, memoised slots, passes over the program."""
from __future__ import annotations

import ast
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from ..errors import TranslateError
from ..model import (
    ClassInfo, FuncInfo, ModuleInfo, ParamInfo, Program, Special, StubFunc, VarInfo,
)
from ..stubs import StubRegistry, is_callable
from ..types import (
    ANY, BOTTOM, INT, NONE, STR, ClassT, Con, FuncT, InstT, ModuleT, Prim, Solver, TupleT, Type,
    TypeLike, Var, children, type_of,
)
from .classes import ClassBuilder
from .patterns import PatternSource
from .symbols import Lookup

_LIBRARY = Path(__file__).resolve().parents[1] / "library"


# --------------------------------------------------------------------------
# Types of expressions that are references, not values.  Like ClassT they are
# never stored in a slot: Engine.expr() turns them into a FuncT first.
# --------------------------------------------------------------------------
class StubRef(Type):
    """A runtime function, or a runtime method bound to ``recv``."""

    __slots__ = ("funcs", "recv", "unbound")

    def __init__(self, funcs: list[StubFunc], recv: Optional[Type] = None, unbound: Any = None):
        self.funcs = funcs
        self.recv = recv
        self.unbound = unbound          # `str.upper`: the class; the first argument is self

    def __repr__(self) -> str:
        return f"builtin {self.funcs[0].name}"


class FuncRef(Type):
    """A user function; ``unbound``: a method taken from the class itself."""

    __slots__ = ("func", "unbound")

    def __init__(self, func: FuncInfo, unbound: Optional[ClassInfo] = None):
        self.func = func
        self.unbound = unbound

    def __repr__(self) -> str:
        return f"function {self.func.name}"


class SpecialRef(Type):
    __slots__ = ("special",)

    def __init__(self, special: Special):
        self.special = special

    def __repr__(self) -> str:
        return self.special.full


REFERENCES = (ClassT, ModuleT, StubRef, FuncRef, SpecialRef)

COMPARE_METHODS = ("__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__")


class EngineBase:
    def __init__(self, program: Program, registry: StubRegistry, lookup: Lookup,
                 patterns: PatternSource, builder: ClassBuilder, cloner: Any):
        self.program = program
        self.options = program.options
        self.registry = registry
        self.lookup = lookup
        self.patterns = patterns
        self.builder = builder
        self.cloner = cloner
        self.solver = Solver(fast_float=program.options.fast_float)
        self.solver.var_tuple_class = registry.cls("tuple")
        self.module: ModuleInfo = program.main
        # Does the program show where it logs from?  `logging` is one of its modules then.
        self.log_places = any(m.name == "logging" for m in program.modules) and any(
            re.search(r"lineno|funcName|pathname|[({$.](filename|module)\b", m.source)
            for m in program.modules if m.name != "logging")
        self.func: Optional[FuncInfo] = None
        self.uncalled: set[FuncInfo] = set()                  # see find_uncalled()
        self.uncalled_params: dict[Var, FuncInfo] = {}
        self.shared: set[Var] = set()
        self.narrow: dict[VarInfo, Type] = {}
        self.settling = False      # BOTTOM will not become anything better any more
        self.in_try = 0            # inside a `try` body: mistakes may be on purpose
        self.final = False         # the last pass: report type errors
        self._reach_state: Any = None
        self._own: dict[ModuleInfo, bool] = {}
        self.dynamic_writes: set[str] = set()                 # x.name = value, x: Any
        self.constant_loops: dict[VarInfo, frozenset[str]] = {}   # for name in ("x", "y")
        self.one_of: dict[VarInfo, frozenset[str]] = {}       # inside `if name in ("x", "y")`
        self.list_cls = registry.cls("list")
        self.dict_cls = registry.cls("dict")
        self.set_cls = registry.cls("set")
        self.tuple_cls = registry.cls("tuple")
        self.iterator_cls = registry.cls("Iterator")

    # -- errors --------------------------------------------------------------
    def fail(self, message: str, node: Optional[ast.AST], hint: Optional[str] = None
             ) -> TranslateError:
        return TranslateError(message, node, self.module.path, hint)

    def error(self, message: str, node: ast.AST, hint: Optional[str] = None) -> Type:
        """A type error.  Types still grow in early passes, so only the last one counts."""
        if self.final:
            raise self.fail(message, node, hint)
        return BOTTOM

    # -- slots ---------------------------------------------------------------
    def memo(self, node: Any, key: Any, make: Any) -> Any:
        table = node.__dict__.setdefault("_memo", {})
        if key not in table:
            table[key] = make()
        return table[key]

    def slot(self, node: Any, key: Any = "slot", initial: Type = BOTTOM) -> Var:
        return self.memo(node, key, lambda: Var(initial))

    def flow(self, src: TypeLike, dst: Var) -> None:
        if self.uncalled:
            owner = self.uncalled_params.get(dst.find())
            inside = self.in_uncalled()
            if owner is not None and not inside:
                self.revive(owner)
            elif inside and type_of(src) is ANY and dst.type is not BOTTOM and dst.find() in self.shared:
                return                                        # never runs; codegen writes a checked cast
        self.solver.flow(src, dst)

    # -- functions nobody calls ----------------------------------------------
    # Their parameters are Any, but what they would store must not turn the fields, globals and
    # parameters that the rest of the program uses into Any.
    def find_uncalled(self) -> None:
        for func in self.program.functions:
            special = func.name.startswith("__") and func.name.endswith("__") and func.name != "__init__"
            if not special and not func.used_as_value and func.kind != "lambda" \
                    and any(p.kind in ("pos", "kwonly") and p.info.var.type is BOTTOM for p in func.params):
                self.uncalled.add(func)

    def in_uncalled(self) -> bool:
        func = self.func
        while func is not None and func not in self.uncalled:
            func = func.parent
        return func is not None

    def revive(self, func: FuncInfo) -> None:
        if func in self.uncalled:
            self.uncalled.remove(func)
            self.solver.changed = True

    def know_slots(self) -> None:
        """Slots can be joined, so these tables are made again for every pass."""
        self.uncalled_params = {p.info.var.find(): f for f in self.uncalled for p in f.params}
        self.shared = {g.var.find() for m in self.program.modules for g in m.globals.values()}
        for c in self.program.classes:
            self.shared.update(i.var.find() for i in [*c.fields.values(), *c.class_attrs.values()])
        for f in self.program.functions:
            if f not in self.uncalled:
                self.shared.update(p.info.var.find() for p in f.params if p.kind in ("pos", "kwonly"))

    def join(self, node: Any, key: Any, *types: TypeLike) -> Type:
        """The join of ``types`` through a slot of ``node`` (widens what it must)."""
        v = self.slot(node, key)
        for t in types:
            self.flow(t, v)
        return v.type

    def box(self, t: TypeLike) -> None:
        """A value of this type is converted to py::Any here."""
        self.solver.widen(type_of(t))

    def con(self, node: Any, key: Any, cls: Any, n: int = 1) -> Con:
        return self.memo(node, key, lambda: Con(cls, tuple(Var() for _ in range(n))))

    def pending(self, *types: Type) -> bool:
        """Is something still unknown (or only known to be None so far)?"""
        return any(t is BOTTOM or (t is NONE and not self.settling) for t in types)

    # -- contexts ------------------------------------------------------------
    @contextmanager
    def context(self, module: ModuleInfo, func: Optional[FuncInfo] = None) -> Iterator[None]:
        saved = self.module, self.func, self.narrow, self.one_of, self.in_try
        self.module, self.func, self.narrow, self.one_of, self.in_try = module, func, {}, {}, 0
        try:
            yield
        finally:
            self.module, self.func, self.narrow, self.one_of, self.in_try = saved

    @contextmanager
    def assuming(self, facts: dict[VarInfo, Type]) -> Iterator[None]:
        saved = self.narrow
        self.narrow = {**saved, **facts}
        try:
            yield
        finally:
            self.narrow = saved

    def current_method(self) -> Optional[FuncInfo]:
        func = self.func
        while func is not None and func.self_name is None:
            func = func.parent
        return func

    # -- annotation seeds ----------------------------------------------------
    def seed(self, annotation: Optional[ast.expr], var: Var, scope: Any,
             cls: Optional[ClassInfo] = None) -> None:
        if annotation is not None:
            seed = self.patterns.seed(self.patterns.user(annotation, scope, cls))
            self.flow(seed, var)
            if self.program.options.trust_annotations and isinstance(type_of(seed), (InstT, Con)) \
                    and not self.in_library(scope.module):    # `x: Any` promises nothing
                var.find().promised = True

    def in_library(self, module: ModuleInfo) -> bool:
        """Is it one of the standard modules that are written in Python?"""
        if module not in self._own:
            self._own[module] = _LIBRARY in Path(module.path).resolve().parents
        return self._own[module]

    def prepare_function(self, func: FuncInfo) -> None:
        if getattr(func, "prepared", False):
            return
        func.prepared = True                                  # type: ignore[attr-defined]
        scope = func.scope                                    # type: ignore[attr-defined]
        cls = func.cls
        for p in func.params:
            annotation = getattr(p, "annotation", None)
            if p.kind == "vararg":
                item = Var()
                self.flow(Con(self.tuple_cls, (item,)), p.info.var)
                self.seed(annotation, item, scope, cls)
            elif p.kind == "kwarg":
                item = Var()
                self.flow(Con(self.dict_cls, (Var(STR), item)), p.info.var)
                self.seed(annotation, item, scope, cls)
            else:
                self.seed(annotation, p.info.var, scope, cls)
        if func.is_generator:
            assert func.yield_var is not None
            self.flow(Con(self.iterator_cls, (func.yield_var,)), func.ret)
        returns = getattr(func.node, "returns", None)
        if returns is not None:
            seed = self.patterns.seed(self.patterns.user(returns, scope, cls)).type
            is_iterator = isinstance(seed, Con) and seed.cls is self.iterator_cls
            if func.is_coroutine and seed is not BOTTOM and seed is not NONE:
                self.flow(seed, func.gen_return_var)          # type: ignore[arg-type]
                self.box(func.gen_return_var)                 # type: ignore[arg-type]
                return
            if seed is not BOTTOM and seed is not NONE and (not func.is_generator or is_iterator):
                self.flow(seed, func.ret)

    def prepare_class(self, cls: ClassInfo) -> None:
        for info in [*cls.fields.values(), *cls.class_attrs.values()]:
            self.prepare_attribute(cls, info)
        for p in getattr(cls, "own_params", []):
            self.seed(p.annotation, p.info.var, cls.scope, cls)   # type: ignore[attr-defined]
        for name, info in cls.class_attrs.items():            # one slot per attribute name
            for base in cls.mro[1:]:
                if not base.is_stub and name in base.class_attrs:
                    self.solver.unify(base.class_attrs[name].var, info.var)
        self.link_overrides(cls)

    def prepare_attribute(self, cls: ClassInfo, info: VarInfo) -> None:
        if getattr(info, "prepared", False):
            return
        info.prepared = True                                  # type: ignore[attr-defined]
        annotation = getattr(info, "annotation", None)
        scope = getattr(info, "annotation_scope", cls.scope)  # type: ignore[attr-defined]
        self.seed(annotation, info.var, scope, cls)
        if info.init_from_classattr is not None:
            self.solver.unify(info.init_from_classattr.var, info.var)
        for other in getattr(info, "merged", []):
            self.solver.unify(other.var, info.var)

    def link_overrides(self, cls: ClassInfo) -> None:
        """An override shares its parameter and return slots with the base method."""
        from .classes import signature
        own = [(n, f, "methods") for n, f in cls.methods.items()
               if f.kind == "method" and n != "__init__" and n != "__post_init__"]
        for name, p in cls.properties.items():
            own.append((name, p.getter, "getter"))
            if p.setter is not None:
                own.append((name, p.setter, "setter"))
        for name, func, table in own:
            for base in cls.mro[1:]:
                if base.is_stub:
                    continue
                if table == "methods":
                    other = base.methods.get(name)
                else:
                    prop = base.properties.get(name)
                    other = getattr(prop, table) if prop is not None else None
                if other is None or other is func or other.kind != func.kind \
                        or signature(other) != signature(func):
                    continue
                if func.overrides is None:
                    func.overrides = other
                other.is_overridden = True
                for a, b in zip(func.params, other.params):
                    self.solver.unify(b.info.var, a.info.var)
                self.solver.unify(other.ret, func.ret)
                if func.yield_var is not None and other.yield_var is not None:
                    self.solver.unify(other.yield_var, func.yield_var)
                if func.is_coroutine and other.is_coroutine:
                    self.solver.unify(other.gen_return_var, func.gen_return_var)   # type: ignore[arg-type]

    # -- passes --------------------------------------------------------------
    def run(self) -> None:
        for func in self.program.functions:
            self.prepare_function(func)
        for cls in self.program.classes:
            self.prepare_class(cls)
        self.settle()
        self.finalise()

    def settle(self) -> None:
        """Repeat passes until nothing moves."""
        for _ in range(400):
            self.solver.changed = False
            self.one_pass()
            if not self.solver.changed:
                return
        raise self.fail("type inference does not terminate on this program (please report it)", None)

    def one_pass(self) -> None:
        if self.uncalled:
            self.know_slots()
        for module in self.program.modules:
            with self.context(module):
                self.block(module.tree.body)                  # type: ignore[attr-defined]
        for func in list(self.program.functions):
            if func.kind != "lambda":                         # evaluated where it is written
                with self.context(func.module, func):
                    self.function_body(func)                  # type: ignore[attr-defined]
        self.implicit_flows()

    def reach(self) -> set[ClassInfo]:
        """The classes whose objects a py::Any can hold: only they can be meant by `x.name` for an x of unknown type.
        Too many only cost speed; an object of any other class raises SystemError there (py::unreachable)."""
        p = self.program
        state = (len(self.solver.boxed), len(p.value_classes), len(p.runtime_names), len(p.classes))
        if state != self._reach_state:
            self._reach_state = state
            found = [c for c in p.classes if c in self.solver.boxed or c in p.value_classes
                     or any(b.is_stub and not b.is_object and b.name not in ("ABC", "Generic", "Protocol")
                            for b in c.mro)                   # `except Exception as e: e.name`
                     or any(n in table for n in p.runtime_names
                            for table in (c.methods, c.fields, c.properties, c.class_attrs))]
            found += [s for c in found for s in c.all_subclasses()]
            p.reachable = {b for c in found for b in c.mro if not b.is_stub}
        return p.reachable

    # -- calls the runtime makes behind the program's back ---------------------
    def implicit_flows(self) -> None:
        for cls in self.program.classes:
            for name in COMPARE_METHODS:
                func = cls.methods.get(name)
                if func is not None and len(func.params) == 1:
                    self.flow(InstT(self.root_class(cls)), func.params[0].info.var)
        if "pickle" in self.program.stub_modules:             # load() returns objects of any class
            for cls in self.program.classes:
                if str(_LIBRARY) not in cls.module.path:
                    self.box(InstT(cls))
        boxed = set()
        for cls in list(self.solver.boxed):
            boxed.add(cls)
            boxed.update(cls.all_subclasses())
        for cls in boxed:
            for c in cls.mro:
                if c.is_stub:
                    continue
                for name, func in c.methods.items():
                    if name.startswith("__") and name.endswith("__") \
                            and name not in ("__init__", "__post_init__"):
                        self.make_dynamic(func)
        for cls in list(self.program.classes):
            value = cls in self.program.value_classes and not cls.is_enum     # kind.create(), with a class in kind
            if value or cls in self.reach():                                  # thing.create(), with an object in thing
                for name in sorted(self.program.dynamic_methods | self.program.dynamic_attrs):
                    func = cls.find_method(name)
                    if func is not None and func.kind == "classmethod" and (value or func.uses_cls and func.cls is not cls):
                        self.cloner.for_class(self, func, cls)
        for cls in self.program.classes:
            if cls not in self.reach():
                continue
            if "_contents" in cls.fields:                     # py_contents() gives it to the runtime
                self.box(cls.fields["_contents"].var)
            attrs = self.program.attrs_of(cls)
            for name in sorted(self.program.dynamic_methods | attrs):
                if name in cls.methods:
                    self.make_dynamic(cls.methods[name], as_value=name in attrs)
                if name in cls.properties:
                    prop = cls.properties[name]
                    self.box(prop.getter.ret)
                    if prop.setter is not None and name in self.dynamic_writes:
                        self.make_dynamic(prop.setter)
                if name in self.dynamic_writes and name in cls.class_attrs:
                    self.own_field(cls, name)
                for table in (cls.fields, cls.class_attrs):
                    if name in table and (name in attrs or is_callable(table[name].var)):
                        if name in self.dynamic_writes:
                            self.solver.set_any(table[name].var)
                        else:
                            self.box(table[name].var)

    def own_field(self, cls: ClassInfo, name: str) -> None:
        """setattr() can give an object its own value of a class attribute."""
        if cls.is_enum or cls.is_namedtuple or cls.dataclass_opts.get("frozen"):
            return
        info = self.builder.field(cls, name, cls.node)
        if info is not None and not getattr(info, "prepared", False):
            self.prepare_attribute(info.owner, info)
            self.solver.changed = True

    @staticmethod
    def root_class(cls: ClassInfo) -> ClassInfo:
        users = [c for c in cls.mro if not c.is_stub and not c.is_protocol]
        root = users[-1] if users else cls
        return root if all(root in c.mro for c in users) else cls

    def make_dynamic(self, func: FuncInfo, as_value: bool = False) -> None:
        """``func`` can be called with anything, and its result goes into a py::Any."""
        self.revive(func)
        for p in func.params:
            self.open_param(p, as_value)
        self.box(func.ret)

    def open_param(self, p: ParamInfo, as_value: bool = False) -> None:
        t = p.info.var.type
        if p.kind == "vararg" and isinstance(t, Con):
            self.solver.set_any(t.args[0])
        elif p.kind == "kwarg" and isinstance(t, Con):
            self.solver.set_any(t.args[1])
        elif t is not ANY:
            self.solver.set_any(p.info.var, force=as_value)

    # -- finalisation --------------------------------------------------------
    def all_slots(self) -> Iterator[Var]:
        for m in self.program.modules:
            for g in m.globals.values():
                yield g.var
        for c in self.program.classes:
            for info in [*c.fields.values(), *c.class_attrs.values()]:
                yield info.var
            if c.enum_value is not None:
                yield c.enum_value
        for f in self.program.functions:
            for info in f.locals.values():
                yield info.var
            yield f.ret
            for v in (f.yield_var, f.gen_return_var, f.send_var):
                if v is not None:
                    yield v

    def memo_slots(self) -> Iterator[Var]:
        """Slots remembered on AST nodes: temporaries, literals' elements, ..."""
        for m in self.program.modules:
            for node in self.live_nodes(m.tree):
                for value in node.__dict__.get("_memo", {}).values():
                    if isinstance(value, Var):
                        yield value
                    elif isinstance(value, Type):
                        yield from children(value)
                    elif isinstance(value, dict):
                        yield from (v for v in value.values() if isinstance(v, Var))
                info = getattr(node, "info", None)
                if isinstance(info, VarInfo):
                    yield info.var
                for v in (getattr(node, "scope", None) or {}).values():
                    if isinstance(v, VarInfo):
                        yield v.var
        for extra in self.cloner.extra_trees:
            for node in ast.walk(extra):
                for value in node.__dict__.get("_memo", {}).values():
                    if isinstance(value, Var):
                        yield value
                    elif isinstance(value, Type):
                        yield from children(value)

    def live_nodes(self, tree: ast.AST) -> Iterator[ast.AST]:
        from ..loader import child_statements
        todo = [tree]
        while todo:
            node = todo.pop()
            yield node
            todo.extend(child_statements(node))

    def finalise(self) -> None:
        self.link_unused()                                    # type: ignore[attr-defined]
        # Functions nobody calls: their unannotated parameters can be anything.
        self.find_uncalled()
        for func in self.program.functions:
            for p in func.params:
                if p.info.var.type is BOTTOM:
                    if func.cls is not None and func.name == "__format__" and p.kind == "pos":
                        self.flow(STR, p.info.var)            # f"{x:spec}" gives a str
                    elif func.cls is not None and func.name.startswith("__") \
                            and func.name.endswith("__") and func.name != "__init__" \
                            and func.name not in ("__call__", "__getitem__", "__setitem__",
                                                  "__contains__", "__delitem__", "__exit__"):
                        self.flow(InstT(func.cls), p.info.var)
                    else:
                        self.solver.set_any(p.info.var)
        self.settle()
        self.settling = True
        self.settle()
        for _ in range(100):
            self.solver.changed = False
            for v in list(self.all_slots()) + list(self.memo_slots()):
                self.settle_slot(v, set())
            if self.solver.changed:
                self.settle()
                continue
            for v in list(self.all_slots()) + list(self.memo_slots()):
                while self.solver.break_cycles(v):
                    pass
            if not self.solver.changed:
                break
            self.settle()
        for _ in range(20):
            self.final = True
            self.solver.changed = False
            self.one_pass()
            if not self.solver.changed:
                return
            self.final = False
            self.settle()
        raise self.fail("type inference does not settle on this program (please report it)", None)

    def settle_slot(self, v: Var, seen: set) -> None:
        root = v.find()
        if root in seen:
            return
        seen.add(root)
        if root.type is BOTTOM:
            self.solver.set_any(root)
            return
        for child in list(children(root.type)):
            self.settle_slot(child, seen)

    # -- small helpers -------------------------------------------------------
    @staticmethod
    def is_prim(t: Type, *prims: Prim) -> bool:
        return any(t is p for p in prims)

    @staticmethod
    def is_int_enum(t: Type) -> bool:
        return isinstance(t, InstT) and any(c.is_stub and c.name in ("IntEnum", "IntFlag", "_IntMixinEnum")
                                            for c in t.cls.mro)

    @staticmethod
    def is_str_enum(t: Type) -> bool:
        return isinstance(t, InstT) and any(c.is_stub and c.name in ("StrEnum", "_StrMixinEnum", "_StrClass")
                                            for c in t.cls.mro)

    def is_con(self, t: Type, *names: str) -> bool:
        return isinstance(t, Con) and any(c.name in names and c.module == "builtins"
                                          for c in t.cls.mro)

    def func_ret_generator(self, func: FuncInfo) -> bool:
        return func.is_generator


__all__ = ["EngineBase", "StubRef", "FuncRef", "SpecialRef", "REFERENCES", "INT", "FuncT", "TupleT"]
