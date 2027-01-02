"""Types of operators: arithmetic, comparison, subscripts, iteration, unpacking."""
from __future__ import annotations

import ast
from typing import Any, Optional

from ..model import ClassInfo, FuncInfo, OpCall, StubValue
from ..stubs import find_stub_method
from ..types import (
    ANY, BOOL, BOTTOM, FLOAT, INT, NONE, STR, ClassT, Con, FixedVar, InstT, TupleT, Type, Var,
)
from .attribute_hooks import AttributeHookMixin
from .classes import signature
from .container_uses import ContainerMixin
from .engine import REFERENCES, EngineBase

BINARY = {
    ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "truediv", ast.FloorDiv: "floordiv",
    ast.Mod: "mod", ast.Pow: "pow", ast.MatMult: "matmul", ast.BitAnd: "and", ast.BitOr: "or",
    ast.BitXor: "xor", ast.LShift: "lshift", ast.RShift: "rshift",
}
SYMBOL = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%",
    ast.Pow: "**", ast.MatMult: "@", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
    ast.LShift: "<<", ast.RShift: ">>",
}
COMPARE = {ast.Eq: ("__eq__", "__eq__"), ast.NotEq: ("__ne__", "__ne__"),
           ast.Lt: ("__lt__", "__gt__"), ast.Gt: ("__gt__", "__lt__"),
           ast.LtE: ("__le__", "__ge__"), ast.GtE: ("__ge__", "__le__")}
UNARY = {ast.USub: "__neg__", ast.UAdd: "__pos__", ast.Invert: "__invert__"}
NUMBERS = (INT, FLOAT, BOOL)
MIXED = "mixed"          # a method whose overrides C++ cannot dispatch


def const_int(node: Any) -> Optional[int]:
    """The value of an integer literal, also negative."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = const_int(node.operand)
        return None if inner is None else -inner
    return None


class OperatorMixin(ContainerMixin, AttributeHookMixin):
    # -- user dunder methods -------------------------------------------------
    def dunder(self, t: Type, name: str) -> Any:
        """FuncInfo of a user operator method, None, or MIXED."""
        if not isinstance(t, InstT):
            return None
        func = t.cls.find_method(name)
        for sub in t.cls.all_subclasses():
            other = sub.methods.get(name)
            if other is not None and (func is None or signature(other) != signature(func)):
                return MIXED
        return func

    def call_method(self, func: FuncInfo, *args: Type) -> Type:
        """Flow ``args`` into the parameters of a user method; its result type."""
        for p, t in zip([p for p in func.params if p.kind in ("pos", "vararg")], args):
            if p.kind == "vararg":
                slot = p.info.var.type
                assert isinstance(slot, Con)
                for extra in args[len(func.params) - 1:]:
                    self.flow(extra, slot.args[0])
                break
            self.flow(t, p.info.var)
        return func.ret.type

    def dynamic(self, node: Any, *types: Type) -> Type:
        """No static C++ operation exists: do it on boxed values.

        ``node.dynamic = True`` tells codegen to box the operands, which then
        behave (and fail) like Python's.
        """
        for t in types:
            self.box(t)
        node.dynamic = True
        return ANY

    # -- binary operators ----------------------------------------------------
    def binary(self, node: Any, op: ast.operator, left: Type, right: Type,
               right_node: Optional[ast.expr] = None, inplace: bool = False) -> Type:
        node.op_call = None
        node.dynamic = False
        result = self._binary(node, op, left, right, right_node, inplace)
        return result

    def _binary(self, node: Any, op: ast.operator, left: Type, right: Type,
                right_node: Optional[ast.expr], inplace: bool) -> Type:
        kind = BINARY[type(op)]
        if self.pending(left, right) and not (left is STR and isinstance(op, ast.Mod)):
            return BOTTOM
        found = self._user_binary(node, kind, left, right, inplace)
        if found is not None:
            return found
        left, right = self.plain_enum(left, right, op), self.plain_enum(right, left, op)
        if left is ANY or right is ANY:
            if left is STR and isinstance(op, ast.Mod):
                return STR
            self.box(left)
            self.box(right)
            return ANY
        if isinstance(op, ast.Mult) and any(map(self.elementwise, (left, right))):
            other = right if self.elementwise(left) else left   # numpy's whole numbers repeat a sequence
            if other is STR:
                return STR
            if isinstance(other, TupleT) or self.is_con(other, "list", "tuple"):
                return self.dynamic(node, left, right)
        if any(left is n for n in NUMBERS) and any(right is n for n in NUMBERS):
            result = self.arithmetic(op, left, right, right_node)
        else:
            result = self.sequence_op(node, op, left, right, inplace)
        if result is None:
            result = self.stub_binary(node, kind, left, right, inplace)
        return self.dynamic(node, left, right) if result is None else result

    def plain_enum(self, t: Type, other: Type, op: Any = None) -> Type:
        """IntEnum members take part in arithmetic as ints."""
        if self.is_int_enum(t) and not (isinstance(other, InstT) and isinstance(t, InstT)
                                        and other.cls is t.cls
                                        and isinstance(op, (ast.BitOr, ast.BitAnd, ast.BitXor))
                                        and any(c.is_stub and c.name == "Flag" for c in t.cls.mro)):
            return INT
        return STR if self.is_str_enum(t) else t

    def _user_binary(self, node: Any, kind: str, left: Type, right: Type,
                     inplace: bool) -> Optional[Type]:
        if not isinstance(left, InstT) and not isinstance(right, InstT):
            return None
        names = ([f"__i{kind}__"] if inplace else []) + [f"__{kind}__"]
        reflected = self.dunder(right, f"__r{kind}__")
        if isinstance(left, InstT):
            # A subclass on the right that overrides the reflected method goes first.
            if isinstance(right, InstT) and right.cls is not left.cls \
                    and left.cls in right.cls.mro and f"__r{kind}__" in right.cls.methods:
                return self.dynamic(node, left, right)
            for name in names:
                func = self.dunder(left, name)
                if func is MIXED:
                    return self.dynamic(node, left, right)
                if func is not None:
                    if func.returns_not_implemented and isinstance(right, InstT) \
                            and reflected is not None and right.cls is not left.cls:
                        return self.dynamic(node, left, right)
                    node.op_call = OpCall(func)
                    return self.call_method(func, right)
        if reflected is MIXED:
            return self.dynamic(node, left, right)
        if reflected is not None and not (isinstance(left, InstT) and isinstance(right, InstT)
                                          and left.cls is right.cls):
            if left is ANY:
                return self.dynamic(node, left, right)
            node.op_call = OpCall(reflected, reflected=True)
            return self.call_method(reflected, left)
        return None

    def arithmetic(self, op: ast.operator, left: Type, right: Type,
                   right_node: Optional[ast.expr]) -> Optional[Type]:
        floats = left is FLOAT or right is FLOAT
        if isinstance(op, ast.Div):
            return FLOAT
        if isinstance(op, ast.MatMult):
            return None
        if isinstance(op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
            return None if floats else BOOL if left is BOOL and right is BOOL else INT
        if isinstance(op, (ast.LShift, ast.RShift)):
            return None if floats else INT
        if isinstance(op, ast.Pow) and not floats:
            exponent = const_int(right_node)
            if right is BOOL:
                return INT
            if exponent is None:
                return ANY                      # negative exponents give a float
            return INT if exponent >= 0 else FLOAT
        return FLOAT if floats else INT

    def sequence_op(self, node: Any, op: ast.operator, left: Type, right: Type,
                    inplace: bool) -> Optional[Type]:
        """str, list, tuple, set and dict operators."""
        if isinstance(op, ast.Mod) and left is STR:
            self.box(right)
            return STR
        if isinstance(op, ast.Mult):
            if any(left is n for n in (INT, BOOL)):
                left, right = right, left
            if not any(right is n for n in (INT, BOOL)):
                return None
            if isinstance(left, TupleT):
                items = self.con(node, "repeat", self.tuple_cls)
                for e in left.elems:
                    self.flow(e, items.args[0])
                return items
            return left if left is STR or self.is_con(left, "list", "tuple") else None
        if isinstance(op, ast.Add):
            if left is STR and right is STR:
                return STR
            if self.is_con(left, "list"):
                if inplace and not self.is_con(right, "list"):
                    item = self.elem_of(right, node, "extend")
                    self.flow(item, left.args[0])             # type: ignore[attr-defined]
                    return left
                if self.is_con(right, "list"):
                    self.solver.unify(left.args[0], right.args[0])   # type: ignore[attr-defined]
                    return left
                return None
            if isinstance(left, TupleT) and isinstance(right, TupleT):
                key = ("concat", tuple(id(e) for e in left.elems + right.elems))
                return self.memo(node, key, lambda: TupleT(left.elems + right.elems))
            if (isinstance(left, TupleT) or self.is_con(left, "tuple")) and \
                    (isinstance(right, TupleT) or self.is_con(right, "tuple")):
                items = self.con(node, "concat", self.tuple_cls)
                for side in (left, right):
                    for e in side.elems if isinstance(side, TupleT) else side.args:   # type: ignore
                        self.flow(e, items.args[0])
                return items
            return None
        if isinstance(op, (ast.BitOr, ast.BitAnd, ast.BitXor, ast.Sub)):
            if self.is_con(left, "set", "frozenset") and self.is_con(right, "set", "frozenset"):
                self.solver.unify(left.args[0], right.args[0])       # type: ignore[attr-defined]
                return left
        if isinstance(op, ast.BitOr) and isinstance(left, Con) and isinstance(right, Con) \
                and left.cls.name in ("dict", "defaultdict", "OrderedDict") \
                and self.is_con(right, "dict"):
            args = right.cls.base_args(right, self.dict_cls)
            if args is not None:
                self.solver.unify(left.args[0], args[0])
                self.solver.unify(left.args[1], args[1])
                return left
        return None

    def stub_binary(self, node: Any, kind: str, left: Type, right: Type,
                    inplace: bool) -> Optional[Type]:
        """Operators of runtime classes: deque, Counter, timedelta, Fraction, views."""
        names = ([f"__i{kind}__"] if inplace else []) + [f"__{kind}__"]
        for t, other, tried in ((left, right, names), (right, left, [f"__r{kind}__"])):
            cls = self.stub_class_of(t)
            if cls is None:
                continue
            for name in tried:
                found = find_stub_method(cls, name)
                if found is None or found[0].is_object:
                    continue
                result = self.stub_with_types(node, found[1], t, [other], quiet=True)
                if result is not None:
                    return result
        return None

    # -- comparison ----------------------------------------------------------
    def compare(self, node: Any, op: ast.cmpop, left: Type, right: Type) -> tuple[Any, Type]:
        """(OpCall or None, result type) of one comparison."""
        if isinstance(op, (ast.Is, ast.IsNot)):
            return None, BOOL
        if isinstance(op, (ast.In, ast.NotIn)):
            return self._contains(node, op, left, right)
        arrays = "numpy" in self.program.stub_modules and len(node.ops) == 1
        if self.pending(left, right) and not (isinstance(left, InstT) or isinstance(right, InstT)):
            return None, BOTTOM if arrays else BOOL           # numpy's arrays give an array
        name, mirrored = COMPARE[type(op)]
        equality = isinstance(op, (ast.Eq, ast.NotEq))
        for t in (left, right):
            if self.elementwise(t):
                return None, t if len(node.ops) == 1 else BOOL   # a < b < c asks for the truth of a < b
        for t, other, wanted, reflected in ((left, right, name, False), (right, left, mirrored, True)):
            if not isinstance(t, InstT):
                continue
            if reflected and not equality and isinstance(left, InstT) and left.cls.value_kind \
                    and left.cls.value_kind == right.cls.value_kind:
                continue                                 # the comparison of int or str answers first
            func = self.dunder(t, wanted)
            if func is None and wanted == "__ne__":
                func = self.dunder(t, "__eq__")
            if func is MIXED:
                for sub in [t.cls, *t.cls.all_subclasses()]:
                    impl = sub.methods.get(wanted) or (sub.methods.get("__eq__") if equality else None)
                    if impl is not None:
                        self.call_method(impl, other)
                self.box(other)
                self.box(t)
                return None, BOOL
            if func is not None:
                if other is ANY or func.returns_not_implemented and isinstance(other, InstT) \
                        and other.cls is not t.cls and self.dunder(other, mirrored) not in (None, func):
                    self.box(t)
                    self.box(other)
                    self.call_method(func, other)
                    return None, BOOL
                result = self.call_method(func, other)
                if equality or wanted != "__ne__":
                    result = BOOL if isinstance(op, ast.NotEq) and func.name == "__eq__" else result
                return OpCall(func, reflected), result
        if left is ANY or right is ANY:
            self.box(left)
            self.box(right)
            return None, ANY if arrays and not {id(left), id(right)} & {id(STR), id(NONE)} else BOOL
        if not equality and not self._ordered(left, right):
            self.dynamic(node, left, right)
        return None, BOOL

    @staticmethod
    def elementwise(t: Type) -> bool:
        """Is this numpy's ndarray?"""
        return isinstance(t, Con) and t.cls.elementwise

    def _ordered(self, left: Type, right: Type) -> bool:
        left, right = self.plain_enum(left, right), self.plain_enum(right, left)
        numeric = [any(t is n for n in NUMBERS) for t in (left, right)]
        if all(numeric):
            return True
        if any(numeric) or NONE in (left, right) or (left is STR) != (right is STR):
            return bool(self.stub_class_of(left) and self.stub_class_of(right)
                        and not self.is_con(left, "list", "tuple", "set", "dict")
                        and not self.is_con(right, "list", "tuple", "set", "dict")
                        and STR not in (left, right) and NONE not in (left, right))
        tuples = [isinstance(t, TupleT) or self.is_con(t, "tuple") for t in (left, right)]
        if any(tuples):
            return all(tuples)
        if isinstance(left, Con) and isinstance(right, Con):
            return left.cls is right.cls or not (self.is_con(left, "list") or self.is_con(right, "list"))
        return True

    def _contains(self, node: Any, op: ast.cmpop, item: Type, container: Type) -> tuple[Any, Type]:
        if isinstance(container, InstT) and not self.is_int_enum(container):
            func = self.dunder(container, "__contains__")
            if func is MIXED:
                self.dynamic(node, item, container)
                return None, BOOL
            if func is not None:
                self.call_method(func, item)
                return OpCall(func, reflected=True), BOOL
        if item is ANY and isinstance(container, (Con, TupleT)):
            return None, BOOL
        if container is ANY:
            self.box(item)
            return None, BOOL
        cls = self.stub_class_of(container) if isinstance(container, Con) else None
        if cls is not None and cls.is_open and find_stub_method(cls, "__contains__"):
            return None, BOOL                                 # "x" in args
        if not isinstance(container, (ClassT, *REFERENCES)) and not self.pending(container):
            elem = self.elem_of(container, node, "contains")
            for t, other in ((elem, item), (item, elem)):
                if isinstance(t, InstT):
                    for c in [t.cls, *t.cls.all_subclasses()]:
                        eq = c.find_method("__eq__")
                        if eq is not None and other is not BOTTOM:
                            self.call_method(eq, other)
        return None, BOOL

    # -- unary ---------------------------------------------------------------
    def unary(self, node: Any, op: ast.unaryop, t: Type) -> Type:
        node.op_call = None
        node.dynamic = False
        if self.pending(t):
            return BOTTOM
        if t is ANY:
            return ANY
        name = UNARY[type(op)]
        func = self.dunder(t, name)
        if func is MIXED:
            return self.dynamic(node, t)
        if func is not None:
            node.op_call = OpCall(func)
            return self.call_method(func)
        t = self.plain_enum(t, t)
        if t is INT or t is BOOL:
            return INT
        if t is FLOAT and not isinstance(op, ast.Invert):
            return FLOAT
        cls = self.stub_class_of(t)
        found = find_stub_method(cls, name) if cls else None
        if found is not None and any(t is not p for p in NUMBERS):
            result = self.stub_with_types(node, found[1], t, [], quiet=True)
            if result is not None:
                return result
        return self.dynamic(node, t)

    # -- iteration -----------------------------------------------------------
    def elem_of(self, t: Type, node: Any, key: Any = "elem") -> Type:
        """What iterating over ``t`` yields.  ``node`` remembers temporaries."""
        if t is BOTTOM or t is NONE:
            return ANY if self.settling else BOTTOM
        if t is ANY:
            return ANY
        if t is STR:
            return STR
        if isinstance(t, TupleT):
            classes = {e.type.cls for e in t.elems if isinstance(e.type, InstT)}
            if len(classes) > 1 and not isinstance(node, ast.For):
                # C++ holds such a tuple's items as py::Any; only a `for` statement converts.
                for e in t.elems:
                    self.box(e.type)
                return ANY
            return self.join(node, (key, "items"), *t.elems)
        if isinstance(t, ClassT) and not t.cls.is_stub and t.cls.is_enum:
            return InstT(t.cls)
        if isinstance(t, InstT):
            return self._elem_of_instance(t, node, key)
        cls = self.stub_class_of(t)
        if isinstance(t, Con) and cls is not None:
            if cls.name in ("list", "set", "frozenset", "tuple", "Iterator"):
                return t.args[0].type
            found = find_stub_method(cls, "__iter__") or find_stub_method(cls, "__getitem__")
            if found is not None:
                args = [] if found[1][0].name == "__iter__" else [INT]
                result = self.stub_with_types(node, found[1], t, args, key=(key, "iter"))
                if found[1][0].name == "__getitem__":
                    return result or BOTTOM
                if isinstance(result, Con) and result.cls is self.iterator_cls:
                    return result.args[0].type
        return self.error(f"'{self.describe(t)}' object is not iterable", node)

    def _elem_of_instance(self, t: InstT, node: Any, key: Any) -> Type:
        cls: ClassInfo = t.cls
        if cls.is_namedtuple:
            return self.join(node, (key, "fields"), *(p.info.var for p in cls.dataclass_fields))
        func = self.dunder(t, "__iter__")
        if func is MIXED:
            self.box(t)
            return ANY
        if func is not None:
            result = self.call_method(func)
            if isinstance(result, InstT):
                step = self.dunder(result, "__next__")
                return step.ret.type if isinstance(step, FuncInfo) else ANY
            return BOTTOM if result is BOTTOM else self.elem_of(result, node, (key, "it"))
        func = self.dunder(t, "__getitem__")
        if isinstance(func, FuncInfo):
            return self.call_method(func, INT)
        func = self.dunder(t, "__next__")
        for stub in cls.stub_bases():
            found = find_stub_method(stub, "__iter__")
            if found is not None:
                result = self.stub_with_types(node, found[1], t, [], key=(key, "iter"))
                return result.args[0].type if isinstance(result, Con) else BOTTOM
        if cls.value_kind == "str" and not cls.is_enum:
            return STR                                       # its characters
        return self.error(f"'{cls.name}' object is not iterable", node)

    # -- subscripts ----------------------------------------------------------
    def index(self, node: Any, base: Type, index_node: ast.expr, index: Type) -> Type:
        """Type of ``base[index]`` (a load); records how it is done on ``node``."""
        node.op_call = None
        node.dynamic = False
        node.tuple_index = None
        is_slice = isinstance(index_node, ast.Slice)
        if isinstance(base, ClassT):
            if not base.cls.is_stub and base.cls.is_enum:
                return InstT(base.cls)
            return base                                       # Stack[int]: the class itself
        if self.pending(base):
            return BOTTOM
        if base is ANY:
            self.box(index)
            return ANY
        if index is ANY and (base is STR or isinstance(base, TupleT) or self.is_con(base, "list", "tuple")) \
                and self._number_or_slice(index_node):
            return self.dynamic(node, base, index)
        if base is STR:
            return STR
        if isinstance(base, TupleT) or isinstance(base, InstT) and base.cls.is_namedtuple:
            return self._tuple_index(node, base, index_node)
        if isinstance(base, InstT):
            func = self.dunder(base, "__getitem__")
            if isinstance(func, FuncInfo):
                node.op_call = OpCall(func)
                return self.call_method(func, index)
            if func is MIXED:
                return self.dynamic(node, base, index)
        if isinstance(base, Con):
            if self.is_con(base, "list", "tuple") and is_slice:
                return base
            if base.cls.name in ("range", "bytes", "bytearray", "memoryview") and is_slice:
                return base
            if self.is_con(base, "list", "tuple"):
                return base.args[0].type
            if base.cls.name == "dict":
                return base.args[1].type
            if base.cls.name == "defaultdict":
                self.flow(index, base.args[0])
                return base.args[1].type
        if base is NONE:                                      # raises when it runs
            return self.dynamic(node, base, index)
        cls = self.stub_class_of(base)
        found = find_stub_method(cls, "__getitem__") if cls is not None else None
        if found is not None and (not is_slice or cls.elementwise):
            result = self.stub_with_types(node, found[1], base, [index])
            return BOTTOM if result is None else result
        what = "slicing" if is_slice and found is not None else "subscripting"
        return self.error(f"{what} a '{self.describe(base)}' object is not supported", node)

    def _number_or_slice(self, node: ast.expr) -> bool:
        """`def __getitem__(self, i): return self.items[i]`, called with x[0] and with x[1:]."""
        func = self.func
        if func is None or func.name != "__getitem__" or not func.params \
                or getattr(node, "sym", None) is not func.params[0].info:
            return False
        return not any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "isinstance"
                       for n in ast.walk(func.node))          # that sorts out which one it is

    def _tuple_index(self, node: Any, base: Type, index_node: ast.expr) -> Type:
        elems: list[Var] = list(base.elems) if isinstance(base, TupleT) else \
            [p.info.var for p in base.cls.dataclass_fields]   # type: ignore[attr-defined]
        i = const_int(index_node)
        if i is not None:
            if not -len(elems) <= i < len(elems):
                return self.error("tuple index out of range", node)
            node.tuple_index = i % len(elems)
            return elems[node.tuple_index].type
        if isinstance(index_node, ast.Slice):
            parts = [index_node.lower, index_node.upper, index_node.step]
            values = [None if p is None else const_int(p) for p in parts]
            if all(p is None or v is not None for p, v in zip(parts, values)):
                chosen = list(range(len(elems)))[slice(*values)]
                node.tuple_index = chosen                     # list: the elements taken
                key = ("slice", tuple(id(elems[c]) for c in chosen))
                return self.memo(node, key, lambda: TupleT(tuple(elems[c] for c in chosen)))
            items = self.con(node, "slice", self.tuple_cls)
            for e in elems:
                self.flow(e, items.args[0])
            return items
        return self.join(node, "any item", *elems)

    def store_index(self, node: Any, base: Type, index_node: ast.expr, index: Type,
                    value: Type) -> None:
        """``base[index] = value``"""
        node.op_call = None
        node.dynamic = False
        node.tuple_index = None
        if self.pending(base):
            return
        if base is ANY:
            self.box(index)
            self.box(value)
            return
        is_slice = isinstance(index_node, ast.Slice)
        if isinstance(base, InstT):
            func = self.dunder(base, "__setitem__")
            if isinstance(func, FuncInfo):
                node.op_call = OpCall(func)
                self.call_method(func, index, value)
                return
            if func is MIXED:
                self.dynamic(node, base, index, value)
                return
        if isinstance(base, Con):
            if self.is_con(base, "list"):
                if is_slice:
                    value = self.elem_of(value, node, "slice value")
                self.flow(value, base.args[0])
                return
            if base.cls.name in ("bytearray", "memoryview") and is_slice:
                return
            args = base.cls.base_args(base, self.dict_cls) if self.is_con(base, "dict") else None
            if args is not None and isinstance(getattr(node.value, "sym", None), StubValue):
                return                                       # os.environ: the runtime checks what goes in
            if args is not None:
                self.flow(index, args[0])
                if not isinstance(args[1], FixedVar):
                    self.flow(value, args[1])
                elif value is FLOAT:
                    self.error(f"a {base.cls.name} can only hold {args[1]!r} values here", node)
                return
            found = find_stub_method(base.cls, "__setitem__")
            if found is not None and (not is_slice or base.cls.elementwise):
                self.stub_with_types(node, found[1], base, [index, value], key="setitem")
                return
        self.error(f"'{self.describe(base)}' object does not support item assignment", node)

    def delete_index(self, node: Any, base: Type, index: Type) -> None:
        node.op_call = None
        node.dynamic = False
        if self.pending(base):
            return
        if base is ANY:
            self.box(index)
            return
        func = self.dunder(base, "__delitem__")
        if isinstance(func, FuncInfo):
            node.op_call = OpCall(func)
            self.call_method(func, index)
            return
        cls = self.stub_class_of(base)
        if cls is None or find_stub_method(cls, "__delitem__") is None:
            self.error(f"'{self.describe(base)}' object does not support item deletion", node)

    # -- names for messages --------------------------------------------------
    @staticmethod
    def describe(t: Type) -> str:
        if isinstance(t, TupleT):
            return "tuple"
        if isinstance(t, (Con, InstT)):
            return t.cls.name
        return "NoneType" if t is NONE else repr(t)
