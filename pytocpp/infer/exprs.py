"""Types of expressions."""
from __future__ import annotations

import ast
from typing import Any, Optional

from ..abcs import class_abcs
from ..errors import TranslateError
from ..async_code import ExceptionClass
from ..model import (
    ClassInfo, FuncInfo, ModuleInfo, ParamInfo, PropertyInfo, SharedField, Special, StubClass, StubFunc,
    StubModule, StubValue, TypeAlias, VarInfo,
)
from ..stubs import find_stub_attr, find_stub_method
from ..types import (
    ANY, BOOL, BOTTOM, FLOAT, INT, NONE, STR, ClassT, Con, FuncT, InstT, ModuleT, OneOf, TupleT, Type, Var, alike,
)
from .classes import member
from .container_uses import COMPARISONS
from .engine import REFERENCES, FuncRef, SpecialRef, StubRef
from .operators import OperatorMixin
from .reach import is_rebound

_CONSTANTS = {int: INT, float: FLOAT, bool: BOOL, str: STR, type(None): NONE}
_CLASS_NAMES = ("__name__", "__qualname__")


def _class_symbols(node: ast.expr) -> list[Any]:
    """The classes of `C`, `(A, B)` and `A | B`."""
    if isinstance(node, ast.Tuple):
        return [s for e in node.elts for s in _class_symbols(e)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _class_symbols(node.left) + _class_symbols(node.right)
    return [getattr(node, "sym", None)]


def module_docstring(tree: ast.Module) -> Optional[str]:
    """``__doc__`` as Python shows it: the compiler removes common indentation."""
    if ast.get_docstring(tree, clean=False) is None:
        return None
    names: dict[str, Any] = {}
    exec(compile(ast.Module(tree.body[:1], []), "<docstring>", "exec"), names)
    return names["__doc__"]


class ExprMixin(OperatorMixin):
    # -- entry points --------------------------------------------------------
    def ref(self, node: ast.expr) -> Type:
        """The type of ``node``; may be a reference (class, module, function)."""
        handler = getattr(self, "x_" + type(node).__name__, None)
        if handler is None:
            raise self.fail(f"{type(node).__name__} is not supported", node)
        try:
            t = handler(node)
        except TranslateError as exc:
            if exc.path is None:
                exc.path = self.module.path
            raise
        node.ty = ANY if t is BOTTOM and self.settling else t    # type: ignore[attr-defined]
        return node.ty if self.settling else t                # type: ignore[attr-defined]

    def expr(self, node: ast.expr) -> Type:
        """The type of ``node`` as a value that can be stored."""
        t = self.ref(node)
        if isinstance(t, REFERENCES):
            t = self.as_value(node, t)
            if t is BOTTOM and self.settling:
                t = ANY
            node.ty = t                                       # type: ignore[attr-defined]
        return t

    def as_value(self, node: ast.expr, t: Type) -> Type:
        """A class or function used as a value becomes a callable."""
        if isinstance(t, FuncRef):
            return self.func_value(t)
        if isinstance(t, ClassT) and self._class_of_object(node) is not None:
            subject = self._class_of_object(node)
            self.box(self.expr(subject))                      # type: ignore[arg-type]
            node.as_object = True                             # type: ignore[attr-defined]
            return ANY
        if isinstance(t, ClassT) and not t.cls.is_stub:
            self.program.value_classes.add(t.cls)
            as_func = t.cls.as_func_type()
            if as_func is None:
                for p in t.cls.ctor_params():
                    self.open_param(p)
                self.box(InstT(t.cls))
                return ANY
            return as_func
        if isinstance(t, ClassT) and t.cls.is_exception and next(
                (c for c in t.cls.mro if "__init__" in c.methods), t.cls).name == "BaseException":
            return ANY                                        # takes any number of arguments
        if isinstance(t, StubRef) and t.unbound is None and len(t.funcs) == 1 \
                and t.funcs[0].params and t.funcs[0].params[0].kind == "vararg":
            return ANY                                        # math.gcd
        if isinstance(t, StubRef) and t.funcs[0].cpp in ("py::zip", "py::itertools::product"):
            return ANY                                        # any number of arguments, too
        if isinstance(t, (StubRef, ClassT)) or isinstance(t, SpecialRef) and t.special.name == "print":
            return self.stub_as_value(node, t)
        if isinstance(t, ModuleT):
            return self.error(f"module '{t.mod.name}' cannot be used as a value", node)
        return self.error(f"'{t!r}' cannot be used as a value here", node)

    def func_value(self, ref: FuncRef) -> Type:
        func = ref.func
        func.used_as_value = True
        self.revive(func)
        if any(p.kind != "pos" for p in func.params):
            self.make_dynamic(func)
            return ANY
        params = tuple(p.info.var for p in func.params)
        if ref.unbound is not None:
            holder = self.memo(func.node, ("self", ref.unbound), lambda: Var(InstT(ref.unbound)))
            params = (holder, *params)
        if func.is_contextmanager:
            return FuncT(params, self.memo(func.node, "manager", lambda: Var(ANY)))
        return FuncT(params, func.ret)

    def stub_as_value(self, node: ast.expr, t: Type) -> Type:
        """A runtime function stored somewhere: its signature follows from its uses."""
        count = self.stub_arity(t)
        args = self.memo(node, "value args", lambda: tuple(Var() for _ in range(count)))
        ret = self.slot(node, "value ret")
        if all(a.type is not BOTTOM for a in args):
            self.flow(self.apply(node, t, [a.type for a in args]), ret)
        return FuncT(args, ret)

    def stub_arity(self, t: Type) -> int:
        if isinstance(t, SpecialRef):
            return 1
        funcs = t.funcs if isinstance(t, StubRef) else self.stub_init(t.cls)   # type: ignore
        required = [sum(p.kind == "pos" and p.default is None for p in f.params)
                    for f in funcs or []]
        is_method = isinstance(t, StubRef) and (t.recv is not None or t.unbound is not None)
        none = is_method or not any(f.params for f in funcs or [])    # time.monotonic
        count = min([c for c in required if c] or [0 if none else 1])
        return count + (isinstance(t, StubRef) and t.unbound is not None)

    # -- boolean context -----------------------------------------------------
    def cond(self, node: ast.expr) -> dict[VarInfo, Type]:
        """Check a condition; returns what is known about variables when it holds."""
        if isinstance(node, ast.BoolOp):
            facts: dict[VarInfo, Type] = {}
            is_and = isinstance(node.op, ast.And)
            for value in node.values:
                with self.assuming(facts):
                    found = self.cond(value)
                if is_and:
                    facts.update(found)
                else:
                    facts.update(self.negated(value))
            node.ty = BOOL                                    # type: ignore[attr-defined]
            return facts if is_and else {}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            self.cond(node.operand)
            node.op_call = None                               # type: ignore[attr-defined]
            node.ty = BOOL                                    # type: ignore[attr-defined]
            return self.negated(node.operand)
        self.expr(node)
        return self.class_test(node)

    def class_test(self, node: ast.expr) -> dict[VarInfo, Type]:
        """`isinstance(x, C)` for a plain variable x and user classes or one safe builtin."""
        if not (isinstance(node, ast.Call) and len(node.args) == 2 and not node.keywords
                and isinstance(node.args[0], ast.Name)
                and isinstance(getattr(node.func, "sym", None), Special)
                and node.func.sym.name == "isinstance"):      # type: ignore[attr-defined]
            return {}
        return self.class_fact(node.args[0], _class_symbols(node.args[1]))

    def class_fact(self, subject: ast.expr, targets: list[Any]) -> dict[VarInfo, Type]:
        """What `isinstance(subject, targets)` proves about a variable."""
        info = getattr(subject, "sym", None)
        if not isinstance(info, VarInfo) or info.captured and info.assign_count > 1 or info.remote:
            return {}
        if len(targets) != 1:
            if targets and all(isinstance(c, ClassInfo) and not c.is_protocol for c in targets):
                return {info: OneOf(tuple(targets))}
            return {}
        target = targets[0]
        if isinstance(target, ClassInfo) and target.is_protocol:
            known = self.narrowed(info, info.var.type)        # its members are found at run time
            return {} if not isinstance(known, InstT) or all(
                member(known.cls, n) for n in target.protocol_members()) else {info: ANY}
        if isinstance(target, ClassInfo):
            return {info: InstT(target)}
        if isinstance(target, StubClass):
            if target.name == "str":                          # a StrEnum member stays what it is
                return {} if self.program.has_value_enums("str") else {info: STR}
            if (target.is_ref or target.name in ("bytes", "bytearray", "memoryview")) \
                    and not target.is_object and not target.type_params:
                return {info: Con(target)}
        return {}

    def negated(self, node: ast.expr) -> dict[VarInfo, Type]:
        """What holds when ``node`` is false (it has been checked already)."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.class_test(node.operand) if not isinstance(node.operand, ast.BoolOp) else {}
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            facts: dict[VarInfo, Type] = {}
            for value in node.values:
                facts.update(self.negated(value))
            return facts
        return {}

    def narrowed(self, info: VarInfo, declared: Type) -> Type:
        known = self.narrow.get(info)
        if isinstance(known, OneOf):
            known = known.common
        if known is None or declared is BOTTOM or declared is known:
            return declared
        if declared is ANY or known is ANY:
            return known
        if isinstance(known, (InstT, Con)) and isinstance(declared, (InstT, Con)) \
                and declared.cls in known.cls.mro:
            return known
        if isinstance(known, InstT) and isinstance(declared, InstT) and known.cls not in declared.cls.mro \
                and not any(known.cls in c.mro for c in declared.cls.all_subclasses()):
            return known                                      # never true in this program, but it must compile
        return declared

    # -- simple expressions --------------------------------------------------
    def x_Constant(self, node: ast.Constant) -> Type:
        t = _CONSTANTS.get(type(node.value))
        if isinstance(node.value, bytes):
            return Con(self.registry.cls("bytes"))
        if t is None:
            if node.value is ...:                             # a[..., 0] of numpy; else a body that does nothing
                return ANY if "numpy" in self.program.stub_modules else NONE
            raise self.fail(f"{type(node.value).__name__} constants are not supported", node)
        return t

    def x_Name(self, node: ast.Name) -> Type:
        if node.is_self:                                      # type: ignore[attr-defined]
            method: FuncInfo = node.method                    # type: ignore[attr-defined]
            assert method.cls is not None
            if method.kind == "classmethod":
                return ClassT(method.cls)
            return InstT(method.cls)
        return self.symbol(node.sym, node)                    # type: ignore[attr-defined]

    def symbol(self, sym: Any, node: ast.expr) -> Type:
        if isinstance(sym, VarInfo):
            return self.narrowed(sym, sym.var.type)
        if isinstance(sym, FuncInfo):
            return FuncRef(sym)
        if isinstance(sym, (ClassInfo, StubClass)):
            return ClassT(sym)
        if isinstance(sym, (ModuleInfo, StubModule)):
            return ModuleT(sym)
        if isinstance(sym, list):
            return StubRef(sym)
        if isinstance(sym, StubValue):
            module = self.registry.module(sym.module)
            pattern = self.patterns.stub(sym.ann, module)     # type: ignore[arg-type]
            return self.memo(sym, "type", lambda: Var(self.instance_of(pattern, {}, sym))).type
        if isinstance(sym, Special):
            if sym.name in ("__name__", "__file__"):
                return STR
            if sym.name == "__doc__":
                return NONE if module_docstring(self.module.tree) is None else STR
            if sym.name == "NotImplemented":
                return ANY
            if sym.name == "__debug__":
                return BOOL
            return SpecialRef(sym)
        if isinstance(sym, TypeAlias):
            if sym.expr is not None and isinstance(sym.expr, (ast.Subscript,)):
                target = self.lookup.static(sym.expr.value, sym.scope)
                if isinstance(target, (ClassInfo, StubClass)):
                    return ClassT(target)
            raise self.fail(f"the type alias '{sym.name}' cannot be used as a value", node)
        raise self.fail(f"unknown name '{ast.unparse(node)}'", node)

    def x_NamedExpr(self, node: ast.NamedExpr) -> Type:
        t = self.expr(node.value)
        info: VarInfo = node.target.sym                       # type: ignore[attr-defined]
        self.flow(t, info.var)
        self.narrow.pop(info, None)
        node.target.ty = info.var.type                        # type: ignore[attr-defined]
        return info.var.type

    def x_JoinedStr(self, node: ast.JoinedStr) -> Type:
        for value in node.values:
            self.expr(value)
        return STR

    def x_FormattedValue(self, node: ast.FormattedValue) -> Type:
        self.expr(node.value)
        if node.format_spec is not None:
            self.expr(node.format_spec)
        return STR

    # -- displays ------------------------------------------------------------
    def x_List(self, node: ast.List) -> Type:
        return self._display(node, self.list_cls)

    def x_Set(self, node: ast.Set) -> Type:
        return self._display(node, self.set_cls)

    def _display(self, node: Any, cls: StubClass) -> Type:
        result = self.con(node, "display", cls)
        for item in node.elts:
            self.flow(self.item_type(item), result.args[0])
        return result

    def item_type(self, item: ast.expr) -> Type:
        """Type of the value(s) one display item contributes."""
        if isinstance(item, ast.Starred):
            t = self.expr(item.value)
            item.ty = t                                       # type: ignore[attr-defined]
            elem = self.elem_of(t, item)
            slot = self.slot(item, "elem_ty")
            self.flow(elem, slot)
            item.elem_ty = slot                               # type: ignore[attr-defined]
            return elem
        return self.expr(item)

    def x_Tuple(self, node: ast.Tuple) -> Type:
        # A long one is a table; as a py::Tuple it would have a template parameter for each item.
        if len(node.elts) > 32 or any(isinstance(e, ast.Starred) for e in node.elts):
            return self._display(node, self.tuple_cls)
        slots = self.memo(node, "tuple", lambda: tuple(Var() for _ in node.elts))
        for item, slot in zip(node.elts, slots):
            self.flow(self.expr(item), slot)
        return self.memo(node, "tuple type", lambda: TupleT(slots))

    @staticmethod
    def is_mapping(t: Type) -> bool:
        """Is it an object of a class of the program that is built on Mapping?"""
        return isinstance(t, InstT) and "Mapping" in class_abcs(t.cls)

    def whole_dict(self, value: ast.expr) -> ast.expr:
        """dict(value), for a mapping behind **"""
        name = ast.copy_location(ast.Name("dict", ast.Load()), value)
        name.sym, name.is_self = self.dict_cls, False         # type: ignore[attr-defined]
        return ast.copy_location(ast.Call(name, [value], []), value)

    def x_Dict(self, node: ast.Dict) -> Type:
        result = self.con(node, "display", self.dict_cls, 2)
        for i, (key, value) in enumerate(zip(node.keys, node.values)):
            t = self.expr(value)
            if key is None and self.is_mapping(t):
                node.values[i] = self.whole_dict(value)
                t = self.expr(node.values[i])
            if key is not None:
                self.flow(self.expr(key), result.args[0])
                self.flow(t, result.args[1])
                continue
            args = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") else None  # type: ignore
            if args is not None:
                self.flow(args[0], result.args[0])
                self.flow(args[1], result.args[1])
            elif t in (ANY, NONE):                            # None: a TypeError when it runs
                self.flow(ANY, result.args[0])
                self.flow(ANY, result.args[1])
            elif not self.pending(t):
                self.error("** needs a dict here", value)
        return result

    # -- comprehensions ------------------------------------------------------
    def _generators(self, node: Any) -> dict[VarInfo, Type]:
        facts: dict[VarInfo, Type] = {}
        for gen in node.generators:
            with self.assuming(facts):
                self.iterate(gen, gen.iter, gen.target)
                for test in gen.ifs:
                    with self.assuming(facts):
                        facts.update(self.cond(test))
        return facts

    def iterate(self, holder: Any, iterable: ast.expr, target: ast.expr) -> None:
        """`for target in iterable` of a loop or comprehension."""
        self._constant_names(iterable, target)
        t = self.ref(iterable)
        plain = self.contents(iterable, t, "__iter__")
        if plain is not iterable:
            holder.iter, t = plain, self.expr(plain)
            iterable = plain
        if isinstance(t, REFERENCES) and not (isinstance(t, ClassT) and not t.cls.is_stub
                                              and t.cls.is_enum):
            t = self.expr(iterable)
        slot = self.slot(holder, "elem_ty")
        self.flow(self.elem_of(t, holder), slot)
        holder.elem_ty = slot
        self.assign(target, slot.type)

    def _constant_names(self, iterable: ast.expr, target: ast.expr) -> None:
        """`for name in ("x", "y")`: remember what ``name`` can be, for getattr and setattr."""
        if not isinstance(iterable, (ast.Tuple, ast.List, ast.Set)):
            return
        rows = [e.elts if isinstance(target, ast.Tuple) and isinstance(e, ast.Tuple) else [e]
                for e in iterable.elts]
        for i, t in enumerate(target.elts if isinstance(target, ast.Tuple) else [target]):
            info = getattr(t, "sym", None)
            values = [row[i].value if i < len(row) and isinstance(row[i], ast.Constant) else None
                      for row in rows]
            if isinstance(info, VarInfo) and info.assign_count == 1 \
                    and all(isinstance(v, str) for v in values):
                self.constant_loops[info] = frozenset(values)

    def _comprehension(self, node: Any, cls: StubClass) -> Type:
        result = self.con(node, "display", cls)
        with self.assuming(self._generators(node)):
            self.flow(self.expr(node.elt), result.args[0])
        return result

    def x_ListComp(self, node: ast.ListComp) -> Type:
        return self._comprehension(node, self.list_cls)

    def x_SetComp(self, node: ast.SetComp) -> Type:
        return self._comprehension(node, self.set_cls)

    def x_GeneratorExp(self, node: ast.GeneratorExp) -> Type:
        return self._comprehension(node, self.iterator_cls)

    def x_DictComp(self, node: ast.DictComp) -> Type:
        result = self.con(node, "display", self.dict_cls, 2)
        with self.assuming(self._generators(node)):
            self.flow(self.expr(node.key), result.args[0])
            self.flow(self.expr(node.value), result.args[1])
        return result

    # -- operators -----------------------------------------------------------
    def x_BinOp(self, node: ast.BinOp) -> Type:
        left, right = self.expr(node.left), self.expr(node.right)
        kind = {ast.Add: "list", ast.BitOr: "dict"}.get(type(node.op), "")
        if kind and self.is_con(left, kind) and self.contents(node.right, right) is not node.right \
                and self.dunder(right, f"__r{'add' if kind == 'list' else 'or'}__") is None:
            node.right = self.contents(node.right, right)     # type: ignore[assignment]
            right = self.expr(node.right)
        return self.binary(node, node.op, left, right, node.right)

    def x_UnaryOp(self, node: ast.UnaryOp) -> Type:
        if isinstance(node.op, ast.Not):
            self.cond(node)
            return BOOL
        return self.unary(node, node.op, self.expr(node.operand))

    def x_BoolOp(self, node: ast.BoolOp) -> Type:
        slot = self.slot(node, "join")
        facts: dict[VarInfo, Type] = {}
        for value in node.values:
            with self.assuming(facts):
                self.flow(self.expr(value), slot)
            if isinstance(node.op, ast.And):
                facts.update(self.class_test(value))
            else:
                facts.update(self.negated(value))
        return slot.type

    def x_Compare(self, node: ast.Compare) -> Type:
        calls, result = [], self.slot(node, "join")
        node.dynamic = False                                  # type: ignore[attr-defined]
        left = self.comparable(node.left)
        if not isinstance(node.ops[0], (ast.Is, ast.IsNot, ast.In, ast.NotIn)):
            left, node.left = self._compared(left, node.left)
        for i, op in enumerate(node.ops):
            right_node = node.comparators[i]
            right = self.comparable(right_node)
            if not any(isinstance(o, (ast.Is, ast.IsNot)) for o in node.ops[i:i + 2]):
                names = ("__contains__",) if isinstance(op, (ast.In, ast.NotIn)) else COMPARISONS
                right, right_node = self._compared(right, right_node, names)
                node.comparators[i] = right_node
            if isinstance(left, REFERENCES) or isinstance(right, REFERENCES):
                call, t = None, BOOL
            else:
                call, t = self.compare(node, op, left, right)
            calls.append(call)
            self.flow(t, result)
            left = right
        node.op_calls = calls                                 # type: ignore[attr-defined]
        return result.type

    def _compared(self, t: Type, node: ast.expr, names: tuple[str, ...] = COMPARISONS) -> tuple[Type, ast.expr]:
        plain = self.contents(node, t, *names)
        return (t, node) if plain is node else (self.expr(plain), plain)

    def comparable(self, node: ast.expr) -> Type:
        """Classes may be compared (`type(x) is Dog`) without becoming callables."""
        t = self.ref(node)
        return t if isinstance(t, ClassT) else self.expr(node) if isinstance(t, REFERENCES) else t

    def x_IfExp(self, node: ast.IfExp) -> Type:
        facts = self.cond(node.test)
        slot = self.slot(node, "join")
        with self.assuming(facts):
            self.flow(self.expr(node.body), slot)
        with self.assuming(self.negated(node.test)):
            self.flow(self.expr(node.orelse), slot)
        return slot.type

    def x_Starred(self, node: ast.Starred) -> Type:
        raise self.fail("starred expression is not allowed here", node)

    # -- subscripts ----------------------------------------------------------
    def x_Subscript(self, node: ast.Subscript) -> Type:
        base = self.ref(node.value)
        if isinstance(base, REFERENCES) and not isinstance(base, ClassT):
            base = self.expr(node.value)
        if isinstance(base, ClassT) and not (not base.cls.is_stub and base.cls.is_enum):
            node.slice.ty = NONE                              # type: ignore[attr-defined]
            for n in ast.walk(node.slice):
                if isinstance(n, ast.expr):
                    n.ty = NONE                               # type: ignore[attr-defined]
            return base
        if isinstance(base, InstT) and base.cls.value_kind == "str" \
                and member(base.cls, "__getitem__") is None:  # a StrEnum member is a str
            node.value = ast.copy_location(ast.Attribute(node.value, base.cls.value_attr, ast.Load()), node.value)
            base = self.expr(node.value)
        plain = node.value if getattr(node, "keeps_object", False) else self.contents(node.value, base, "__getitem__")
        if plain is not node.value:
            node.value, base = plain, self.expr(plain)
        return self.index(node, base, node.slice, self.expr(node.slice))

    def x_Slice(self, node: ast.Slice) -> Type:
        for part in (node.lower, node.upper, node.step):
            if part is not None:
                self.expr(part)
        return Con(self.registry.cls("slice"))

    # -- functions -----------------------------------------------------------
    def x_Lambda(self, node: ast.Lambda) -> Type:
        func: FuncInfo = node.func                            # type: ignore[attr-defined]
        self.prepare_function(func)
        self.defaults(func)
        saved = self.narrow
        with self.context(self.module, func):
            self.narrow = {v: t for v, t in saved.items() if not is_rebound(v)}
            self.flow(self.expr(node.body), func.ret)
        return self.func_value(FuncRef(func))

    def defaults(self, func: FuncInfo) -> None:
        """Default values are evaluated where the function is defined."""
        for p in func.params:
            if p.default is not None:
                self.flow(self.expr(p.default), p.info.var)

    def x_Yield(self, node: ast.Yield) -> Type:
        func = self.func
        assert func is not None and func.yield_var is not None
        t = NONE if node.value is None else self.expr(node.value)
        self.flow(t, func.yield_var)
        if getattr(node, "unused", False):
            return NONE
        if func.send_var is None:
            func.send_var = Var(ANY)
        return ANY

    def x_YieldFrom(self, node: ast.YieldFrom) -> Type:
        func = self.func
        assert func is not None and func.yield_var is not None
        self.flow(self.elem_of(self.expr(node.value), node), func.yield_var)
        if getattr(node, "unused", False):
            return NONE
        call = getattr(node.value, "call", None)
        target = call.target if call is not None and call.kind in ("func", "method", "super") else None
        if getattr(node, "awaits", False) and isinstance(target, FuncInfo) and target.is_coroutine:
            return target.gen_return_var.type                 # type: ignore[union-attr]
        return ANY

    def x_ExceptionClass(self, node: ExceptionClass) -> Type:
        self.expr(node.value)
        return ANY

    # -- attributes ----------------------------------------------------------
    def x_Attribute(self, node: ast.Attribute) -> Type:
        if self.is_super(node.value) and not self.super_contents(node):
            return self.super_attribute(node)
        self.name_the_object(node)
        base = self.ref(node.value)
        if not node.attr.startswith("_"):
            plain = self.contents(node.value, base, node.attr)
            if plain is not node.value:
                node.value, base = plain, self.expr(plain)
        if isinstance(base, SpecialRef):
            raise self.fail(f"'{ast.unparse(node)}' is not supported", node)
        node.sym = None                                       # type: ignore[attr-defined]
        if node.attr in _CLASS_NAMES and self._class_of_object(node.value) is not None:
            self.access(node, "special", node.attr)           # type(x).__name__
            return STR
        other = self._other_side(node.value, base, node.attr)
        if other is not None:
            base = node.value.ty = other                      # type: ignore[attr-defined]
        if isinstance(base, InstT) and base.cls.value_kind and self._value_method(base.cls, node.attr):
            node.value = ast.copy_location(ast.Attribute(node.value, base.cls.value_attr, ast.Load()), node.value)
            base = self.expr(node.value)
        shared = self.shared_field(node, base)
        if shared is not None:
            self.access(node, "shared", shared)
            return shared.parts[0][1].var.type
        return self.attribute(node, base, node.attr)

    def shared_field(self, node: ast.Attribute, base: Type, store: bool = False) -> Optional[SharedField]:
        """The field ``node`` means after `isinstance(x, (A, B))`, when A and B do not have it from a common base."""
        sym = getattr(node.value, "sym", None) if isinstance(node.value, ast.Name) else None
        known = self.narrow.get(sym) if isinstance(sym, VarInfo) else None
        if not isinstance(known, OneOf) or getattr(node, "called", False) or getattr(node.value, "is_self", False) \
                or not (base is ANY or isinstance(base, InstT)):
            return None
        if isinstance(base, InstT) and (member(base.cls, node.attr) or ("dynamic",))[0] != "dynamic":
            return None
        parts: list[tuple[ClassInfo, VarInfo]] = []
        for cls in known.classes:
            found = member(cls, node.attr)
            if found is None or found[0] != "field" or found[1].inherits \
                    or store and cls.dataclass_opts.get("frozen"):
                return None
            parts.append((cls, found[1]))
        first = parts[0][1].var
        if len({info.cpp_name for _, info in parts}) > 1:
            return None
        for _, info in parts[1:]:
            if first.type is not BOTTOM and info.var.type is not BOTTOM and not alike(first.type, info.var.type):
                return None
        for _, info in parts[1:]:
            self.solver.unify(first, info.var)                # C++ needs one type, also later
        return SharedField(parts)

    def _value_method(self, cls: ClassInfo, name: str) -> bool:
        """`member.upper()` in a StrEnum: a method of str that the enum class does not have."""
        if member(cls, name) is not None or any(
                find_stub_attr(s, name) or find_stub_method(s, name) for s in cls.stub_bases()):
            return False
        return bool(find_stub_method(self.registry.cls(cls.value_kind), name))   # type: ignore[arg-type]

    def _other_side(self, node: ast.expr, base: Type, name: str) -> Optional[Type]:
        """`if isinstance(x, Mixin): x.name`, where x was declared as another class that does
        not have the attribute: only a class with both as bases gets here."""
        sym = getattr(node, "sym", None) if isinstance(node, ast.Name) else None
        known = self.narrow.get(sym) if isinstance(sym, VarInfo) else None
        if not isinstance(known, InstT) or not isinstance(base, (InstT, Con)) or known is base \
                or base.cls in known.cls.mro or known.cls in base.cls.mro:
            return None
        has = member(base.cls, name) is not None if isinstance(base, InstT) else False
        stubs = base.cls.stub_bases() if isinstance(base, InstT) else [base.cls]
        if has or any(find_stub_attr(s, name) or find_stub_method(s, name) for s in stubs) \
                or not any(base.cls in c.mro and known.cls in c.mro for c in self.program.classes):
            return None
        return known if member(known.cls, name) is not None else None

    @staticmethod
    def _class_of_object(value: ast.expr) -> Optional[ast.expr]:
        """x of `type(x)` or `x.__class__`."""
        if isinstance(value, ast.Call) and len(value.args) == 1 and not value.keywords \
                and getattr(getattr(value.func, "sym", None), "name", "") == "type":
            return value.args[0]
        if isinstance(value, ast.Attribute) and value.attr == "__class__":
            return value.value
        return None

    def name_the_object(self, node: ast.Attribute) -> None:
        """`type(x).name`, where x can be an object of a subclass: the object itself knows
        which class attribute or class function that is.  The node becomes `x.name`, marked
        ``of_class``."""
        subject = self._class_of_object(node.value)
        if not isinstance(subject, ast.Name) or node.attr in _CLASS_NAMES:
            return
        t = self.ref(subject)
        if not isinstance(t, InstT) or t.cls.is_enum or not t.cls.all_subclasses():
            return
        found = None if t.cls.is_stub else next(
            (c.class_attrs.get(node.attr) or c.methods.get(node.attr) for c in t.cls.mro
             if not c.is_stub and (node.attr in c.class_attrs or node.attr in c.methods)), None)
        if isinstance(found, VarInfo) or found is None and not isinstance(node.ctx, ast.Load) \
                or found is not None and found.kind in ("staticmethod", "classmethod"):
            node.value, node.of_class = subject, True         # type: ignore[attr-defined]

    def access(self, node: ast.expr, kind: str, sym: Any) -> None:
        node.access = kind                                    # type: ignore[attr-defined]
        node.sym = sym                                        # type: ignore[attr-defined]

    def attribute(self, node: ast.expr, base: Type, name: str) -> Type:
        if isinstance(base, ModuleT):
            found = self.lookup.member(base.mod, name)
            if found is None:
                raise self.fail(f"module '{base.mod.name}' has no attribute '{name}'"
                                + (" in the C++ runtime" if base.mod.is_stub else ""), node)
            self.access(node, "module", found)
            return self.symbol(found, node)
        if isinstance(base, (ClassT, FuncRef, StubRef)) and name in _CLASS_NAMES:
            self.access(node, "special", name)
            return STR
        if isinstance(base, ClassT):
            return self._class_attribute(node, base, name)
        if isinstance(base, FuncRef) and base.func.cache and name in ("cache_info", "cache_clear"):
            self.access(node, "special", name)
            return SpecialRef(Special("functools", name))
        if isinstance(base, (FuncRef, StubRef)):
            return self.error(f"function attribute '{name}' is not supported", node)
        if self.pending(base):
            node.access = "dynamic"                           # type: ignore[attr-defined]
            return BOTTOM
        if name == "__class__":
            self.access(node, "special", name)
            return self.class_of(base, node)
        if isinstance(base, FuncT) and name in _CLASS_NAMES:
            self.access(node, "special", name)
            return STR
        if isinstance(base, FuncT) and isinstance(base.ret.type, InstT) and not base.ret.type.cls.is_enum:
            info = next((c.class_attrs[name] for c in base.ret.type.cls.mro
                         if not c.is_stub and name in c.class_attrs), None)
            if info is not None:                              # `cls.name`: a class, or AttributeError
                self.program.value_reads.add(name)
                self.access(node, "dynamic", None)
                node.of_kind = info                           # type: ignore[attr-defined]
                return info.var.type
            func = base.ret.type.cls.find_method(name)
            if func is not None and func.kind in ("staticmethod", "classmethod"):
                return self.dynamic_attribute(node, base, name)
        if isinstance(base, FuncT) and base.ret.type is ANY:  # a class without a common base
            return self.dynamic_attribute(node, base, name)
        if base is ANY:
            if getattr(node, "of_class", False):
                raise self.fail(f"type(x).{name} needs an x whose class is known", node)
            return self.dynamic_attribute(node, base, name)
        if isinstance(base, InstT):
            return self._instance_attribute(node, base, name)
        return self._stub_attribute(node, base, name)

    def dynamic_attribute(self, node: ast.expr, base: Type, name: str) -> Type:
        """Decided at run time, by name."""
        self.access(node, "dynamic", None)
        self.box(base)
        used = self.program.dynamic_methods if getattr(node, "called", False) \
            else self.program.dynamic_attrs
        if name not in used:
            used.add(name)
            self.solver.changed = True
        return ANY

    def class_of(self, t: Type, node: ast.expr) -> Type:
        """`type(x)`: known when the class has no subclasses, otherwise a dynamic value."""
        if isinstance(t, InstT):
            if not t.cls.all_subclasses():
                return ClassT(t.cls)
            self.box(t)
        return ANY

    def _class_attribute(self, node: ast.expr, base: ClassT, name: str) -> Type:
        cls = base.cls
        if cls.is_stub:
            method = find_stub_method(cls, name)
            if method is not None:
                self.access(node, "stubmethod", method[1])
                static = method[1][0].is_static
                if static and method[1][0].is_property:       # date.max
                    self.access(node, "stubattr", method[1])
                    return self.stub_attr_type(node, cls, (method[0], method[1][0].ret), None)
                return StubRef(method[1], None if not static else base, None if static else cls)
            attr = find_stub_attr(cls, name)
            if attr is not None:
                self.access(node, "stubattr", attr[1])
                return self.stub_attr_type(node, cls, attr, None)
            return self.error(f"type object '{cls.name}' has no attribute '{name}' "
                              "in the C++ runtime", node)
        if cls.is_enum and name == "__members__":
            self.access(node, "special", name)
            members = self.con(node, "members", self.dict_cls, 2)
            self.flow(STR, members.args[0])
            self.flow(InstT(cls), members.args[1])
            return members
        if cls.is_namedtuple and name in ("_make", "_fields"):
            self.access(node, "special", name)
            if name == "_fields":
                items = self.con(node, "fields", self.tuple_cls)
                self.flow(STR, items.args[0])
                return items
            return SpecialRef(Special("namedtuple", "_make"))
        for c in cls.mro:
            if c.is_stub:
                continue
            if name in c.nested:
                self.access(node, "module", c.nested[name])
                return ClassT(c.nested[name])
            if name in c.methods:
                func = c.methods[name]
                if func.kind == "classmethod" and c is not cls:
                    func = self.cloner.for_class(self, func, cls)
                self.access(node, "method", func)
                return FuncRef(func, cls if func.kind == "method" else None)
            if name == "__init__" and c.own_constructor() is not None:
                self.access(node, "method", c.own_constructor())
                return FuncRef(c.own_constructor(), cls)
            if name in c.class_attrs:
                info = c.class_attrs[name]
                if getattr(info, "is_enum_member", False):
                    self.access(node, "enum_member", info)
                    return InstT(cls)
                self.access(node, "classattr", info)
                return info.var.type
            if name in c.properties:
                return self.error(f"property '{name}' read through the class", node)
        for stub in cls.stub_bases():
            method = find_stub_method(stub, name)
            if method is not None:
                self.access(node, "stubmethod", method[1])
                return StubRef(method[1], None, cls)
        if name in ("__mro__", "mro", "__bases__", "__base__", "__subclasses__", "__dict__"):
            return self.error(f"{cls.name}.{name} is not supported: classes are not run-time "
                              "values in C++ (only [c.__name__ for c in C.__mro__] works)", node)
        return self.error(f"type object '{cls.name}' has no attribute '{name}'", node)

    def _instance_attribute(self, node: ast.expr, base: InstT, name: str) -> Type:
        cls = base.cls
        if getattr(node, "of_class", False):
            info = next((c.class_attrs[name] for c in cls.mro
                         if not c.is_stub and name in c.class_attrs), None)
            if info is not None:
                self.program.class_reads.add(name)
                self.access(node, "classattr", info)
                return info.var.type
        if cls.is_enum and name in ("value", "name", "_value_", "_name_") \
                and cls.lookup(name) is None:
            self.access(node, "stubattr", name)
            return STR if "name" in name else cls.enum_value.type
        found = member(cls, name)
        if found is None:
            return self._inherited_attribute(node, base, name)
        kind, info = found
        if kind == "dynamic":
            return self.dynamic_attribute(node, base, name)
        self.access(node, kind, info)
        if kind == "property":
            return info.getter.ret.type
        if kind == "method":
            return FuncRef(info)
        if kind == "classattr" and getattr(info, "is_enum_member", False):
            node.access = "enum_member"                       # type: ignore[attr-defined]
            return InstT(cls)
        return info.var.type

    def _inherited_attribute(self, node: ast.expr, base: InstT, name: str) -> Type:
        """Attributes of the runtime base class, of namedtuples, and mistakes."""
        cls = base.cls
        for stub in cls.stub_bases():
            attr = find_stub_attr(stub, name)
            if attr is not None:
                self.access(node, "stubattr", attr[1])
                return self.stub_attr_type(node, stub, attr, base)
            method = find_stub_method(stub, name)
            if method is not None:
                return self._stub_member(node, base, stub, method[1])
        if cls.is_namedtuple and name in ("_replace", "_asdict", "count", "index"):
            self.access(node, "special", name)
            return SpecialRef(Special("namedtuple", name))
        for c in cls.mro:
            if not c.is_stub and name in c.nested:
                self.access(node, "module", c.nested[name])
                return ClassT(c.nested[name])
        method = find_stub_method(self.registry.cls("object"), name)
        if method is not None:
            self.access(node, "stubmethod", method[1])
            return StubRef(method[1], base)
        found = self.missing_attribute(node, cls, name)
        if found is not None:
            return found
        if self.in_try:
            return self.dynamic_attribute(node, base, name)   # AttributeError at run time
        return self.error(f"'{cls.name}' object has no attribute '{name}'", node)

    def _stub_attribute(self, node: ast.expr, base: Type, name: str) -> Type:
        cls = self.stub_class_of(base)
        if cls is not None:
            attr = find_stub_attr(cls, name)
            if attr is not None:
                self.access(node, "stubattr", attr[1])
                return self.stub_attr_type(node, cls, attr, base)
            method = find_stub_method(cls, name)
            if method is not None:
                return self._stub_member(node, base, cls, method[1])
        if cls is not None and cls.is_open:                   # a Namespace: by name, but only there
            self.access(node, "dynamic", None)
            return ANY
        if (self.in_try or base is NONE) and isinstance(node, ast.Attribute):
            # AttributeError at run time.  Always None: `if x: x.close()` that never happens.
            return self.dynamic_attribute(node, base, name)
        return self.error(f"'{self.describe(base)}' object has no attribute '{name}' "
                          "in the C++ runtime", node)

    def _stub_member(self, node: ast.expr, base: Type, cls: StubClass,
                     funcs: list[StubFunc]) -> Type:
        if funcs[0].is_property:
            self.access(node, "stubattr", funcs[0])
            result = self.stub_with_types(node, funcs, base, [])
            return BOTTOM if result is None else result
        self.access(node, "stubmethod", funcs)
        return StubRef(funcs, base)

    # -- super() -------------------------------------------------------------
    @staticmethod
    def is_super(node: ast.expr) -> bool:
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and isinstance(getattr(node.func, "sym", None), Special) \
            and node.func.sym.name == "super"                 # type: ignore[attr-defined]

    def super_attribute(self, node: ast.Attribute) -> Type:
        """`super().name`: a FuncInfo, PropertyInfo, StubFunc or None in ``.sym``."""
        from ..model import CallInfo
        call = node.value
        assert isinstance(call, ast.Call)
        method = self.current_method()
        if method is None or method.cls is None:
            raise self.fail("super() outside a method", node)
        cls = method.cls
        if call.args:
            named = getattr(call.args[0], "sym", None)
            if len(call.args) != 2 or named is not cls:
                raise self.fail("only super() or super(ThisClass, self) is supported", call)
            for a in call.args:
                self.ref(a)
        call.func.ty = ANY                                    # type: ignore[attr-defined]
        call.call = CallInfo("special", "super")              # type: ignore[attr-defined]
        call.ty = InstT(cls)                                  # type: ignore[attr-defined]
        node.super_targets = []                               # type: ignore[attr-defined]
        found: Any = self.next_in_mro(cls, cls, node.attr)
        if cls.virtual_bases:
            for sub in cls.all_subclasses():
                other = self.next_in_mro(sub, cls, node.attr)
                if isinstance(other, FuncInfo) and other not in node.super_targets:   # type: ignore
                    node.super_targets.append(other)          # type: ignore[attr-defined]
            if isinstance(found, FuncInfo) and found not in node.super_targets:   # type: ignore
                node.super_targets.insert(0, found)           # type: ignore[attr-defined]
            if found is None and node.super_targets:          # type: ignore[attr-defined]
                found = node.super_targets[0]                 # type: ignore[attr-defined]
        self.access(node, "super", found)
        if isinstance(found, FuncInfo):
            if method.kind == "classmethod" and found.kind == "classmethod" and found.cls is not cls:
                found = self.cloner.for_class(self, found, cls, name=f"{found.cls.name}")
                node.sym = found                              # type: ignore[attr-defined]
            return FuncRef(found)
        if isinstance(found, PropertyInfo):
            return found.getter.ret.type
        if isinstance(found, list):
            return StubRef(found, InstT(cls))
        if node.attr in ("__init__", "__post_init__"):
            return StubRef([], InstT(cls))
        return self.error(f"'super' object has no attribute '{node.attr}'", node)

    @staticmethod
    def next_in_mro(start: ClassInfo, after: ClassInfo, name: str) -> Any:
        rest = start.mro[start.mro.index(after) + 1:]
        for c in rest:
            if c.is_stub:
                if name in c.methods and not (c.is_object and name == "__init__"):
                    return c.methods[name]
            elif name == "__init__" and c.own_constructor() is not None:
                return c.own_constructor()
            elif name in c.methods:
                return c.methods[name]
            elif name in c.properties:
                return c.properties[name]
        return None


__all__ = ["ExprMixin", "ParamInfo", "INT"]
