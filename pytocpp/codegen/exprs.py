"""Expressions: names, operators, displays, subscripts, attributes, f-strings."""
from __future__ import annotations

import ast
import sys
from typing import Callable, Optional

from ..async_code import ExceptionClass
from ..model import (ClassInfo, FuncInfo, ModuleInfo, PropertyInfo, Special, StarItem, StubClass, StubFunc, StubValue,
                     VarInfo)
from ..names import cpp_ident
from ..types import (ANY, BOOL, FLOAT, INT, NONE, STR, ClassT, Con, FuncT, InstT, TupleT, Type,
                     TypeLike, Var, type_of)
from .analysis import yields
from .base import EmitterBase
from .context import class_has_member
from .cpptypes import needs_init, slot
from .literals import constant, string_literal
from .writer import (P_ADD, P_AND, P_ASSIGN, P_COND, P_EQ, P_MUL, P_OR, P_PRIMARY, P_REL,
                     P_UNARY, Ex, join_code)

_ELEMENTWISE = {"eq": "equal", "ne": "not_equal", "lt": "less", "le": "less_equal", "gt": "greater", "ge": "greater_equal"}
_INFIX = {ast.Add: ("+", P_ADD), ast.Sub: ("-", P_ADD), ast.Mult: ("*", P_MUL)}
NATIVE = {**_INFIX, ast.FloorDiv: ("/", P_MUL), ast.Mod: ("%", P_MUL), ast.BitAnd: ("&", 7), ast.BitXor: ("^", 6),
          ast.BitOr: ("|", 5), ast.LShift: ("<<", 11), ast.RShift: (">>", 11)}          # of ints, see ranges.py
_FUNCS = {ast.Div: "truediv", ast.FloorDiv: "floordiv", ast.Mod: "mod", ast.Pow: "pow_",
          ast.MatMult: "matmul", ast.BitAnd: "bit_and", ast.BitOr: "bit_or",
          ast.BitXor: "bit_xor", ast.LShift: "lshift", ast.RShift: "rshift"}
_COMPARE = {ast.Eq: ("==", "eq", P_EQ), ast.NotEq: ("!=", "ne", P_EQ), ast.Lt: ("<", "lt", P_REL),
            ast.LtE: ("<=", "le", P_REL), ast.Gt: (">", "gt", P_REL), ast.GtE: (">=", "ge", P_REL)}
_NUMBERS = (INT, FLOAT)
OPERATORS = {ast.Add: "Add", ast.Sub: "Sub", ast.Mult: "Mul", ast.Div: "TrueDiv", ast.FloorDiv: "FloorDiv", ast.Mod: "Mod",
             ast.Pow: "Pow", ast.MatMult: "MatMul", ast.BitAnd: "And", ast.BitOr: "Or", ast.BitXor: "Xor",
             ast.LShift: "LShift", ast.RShift: "RShift"}
_CONVERSIONS = {-1: "", 115: "!s", 114: "!r", 97: "!a"}


def is_number(node: ast.expr) -> bool:
    """A nonzero numeric literal."""
    return (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool) and node.value != 0)


def const_int(node: Optional[ast.expr]) -> Optional[int]:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = const_int(node.operand)
        return None if value is None else -value
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    return None


class ExpressionMixin(EmitterBase):
    """``expr`` is the entry point; the result has the node's own type."""

    def expr(self, node: ast.expr, want: Optional[TypeLike] = None) -> Ex:
        """Emit ``node``.  ``want`` is only a hint about where the value goes."""
        handler: Optional[Callable] = getattr(self, "_x_" + type(node).__name__, None)
        if handler is None:
            raise self.error(f"{type(node).__name__} expressions are not supported", node)
        ex = self.steady(handler(node, slot(want) if want is not None else None))
        # A variable narrowed by isinstance() or `is not None` has a wider slot.
        if isinstance(node, (ast.Name, ast.Attribute, ast.Subscript)) and not ex.raw:
            ty = self.ty(node)
            if ty is not NONE and not isinstance(ty, ClassT) and not self.types.same(ex.ty, ty):
                if want is None or not self.types.same(ex.ty, slot(want)):
                    return self.types.convert(ex, ty)
        return ex

    def value(self, node: ast.expr, to: TypeLike, explicit: bool = False) -> Ex:
        """``node`` converted to the type ``to``."""
        self._keep_type(node, slot(to))
        return self.types.convert(self.expr(node, to), to, explicit)

    def _keep_type(self, node: ast.expr, to: Type) -> None:
        """A list or dict of the runtime, such as os.environ, cannot become one of other types: C++ would copy it."""
        sym = getattr(node, "sym", None)
        if not isinstance(sym, StubValue) or not isinstance(sym.ann, ast.Subscript):
            return
        items = sym.ann.slice.elts if isinstance(sym.ann.slice, ast.Tuple) else [sym.ann.slice]    # type: ignore
        if isinstance(to, Con) and any(getattr(item, "id", "") == "str" and type_of(arg) is not STR
                                       for item, arg in zip(items, to.args)):
            name, kind = f"{sym.module}.{sym.name}", ast.unparse(sym.ann.value)       # type: ignore[attr-defined]
            raise self.error(f"{name} is always a {ast.unparse(sym.ann)}, but here it shares a variable with a "
                             f"{kind} of other types", node, f"use a copy: {kind}({name})")

    def own(self, node: ast.expr) -> Ex:
        """``node`` with a C++ type template arguments can be deduced from."""
        ex = self.expr(node)
        if ex.void or (ex.raw and isinstance(ex.ty, FuncT)):
            return self.types.convert(ex, ex.ty, explicit=True)
        return ex

    def boxed(self, node: ast.expr) -> Ex:
        """``node`` as a py::Any: the operation is decided at run time."""
        return self.value(node, ANY, explicit=True)

    def receiver(self, node: ast.expr) -> str:
        """``node`` as the left side of ``.`` or ``->``."""
        ex = self.expr(node)
        return self.types.convert(ex, ex.ty, explicit=ex.raw).paren(P_PRIMARY)

    # -- constants and names -----------------------------------------------
    def _x_Constant(self, node: ast.Constant, want: Optional[Type]) -> Ex:
        if node.value is ... and "numpy" in self.gen.program.stub_modules:
            return Ex("py::numpy::rest()", ANY)
        ex = constant(node.value, self.ty(node))
        if ex is None:
            raise self.error(f"{type(node.value).__name__} constants are not supported", node)
        return ex

    def _x_Name(self, node: ast.Name, want: Optional[Type]) -> Ex:
        if getattr(node, "is_self", False):
            if node.method.kind == "classmethod":             # cls: every class has its own copy
                return self.symbol(self.cls or node.method.cls, node, want)
            return self.self_value(node)
        return self.symbol(node.sym, node, want)

    def self_value(self, node: ast.expr) -> Ex:
        ty = self.ty(node)
        if self.self_expr != "this":
            return Ex(self.self_expr, ty)
        return Ex("py::self(this)", ty)

    def enum_members(self, cls: ClassInfo, node: ast.expr) -> Ex:
        """An enum class used as an iterable."""
        ty = Con(self._list_class(node), (Var(InstT(cls)),))
        return Ex(f"{self.class_ref(cls)}::py_members()", ty)

    def symbol(self, sym: object, node: ast.expr, want: Optional[Type]) -> Ex:
        """A resolved name used as a value."""
        if isinstance(sym, VarInfo):
            if getattr(sym, "is_enum_member", False):       # inside the class body: its value
                return Ex(f"{self.class_ref(sym.owner)}::{sym.cpp_name}->value", slot(sym.var))
            return self.read_var(sym)
        if isinstance(sym, ClassInfo) and sym.is_enum:
            for ty in (self.ty(node), want):
                if isinstance(ty, FuncT) and len(ty.params) == 1:         # map(Color, numbers)
                    return Ex(f"[]({self.types.slot(ty.params[0])} value) {{ return "
                              f"{self.class_ref(sym)}::py_from_value(value); }}", ty, raw=True,
                              meta=f'{{.name = "{sym.qualname}"{self._class_tag(sym, node)}}}')
            if getattr(node, "ty", None) is ANY and sym.enum_members:
                return Ex(f'py::enum_type<{self.class_ref(sym)}>({{.name = "{sym.qualname}", '
                          f'.params = {{"value"}}{self._class_tag(sym, node)}}})', ANY)
            return self.enum_members(sym, node)
        if isinstance(sym, FuncInfo):
            if sym.decorated_as is not None:
                return self.read_var(sym.decorated_as)
            return self.func_value(sym, node)
        if isinstance(sym, (ClassInfo, StubClass)):
            return self.class_value(sym, node, want)
        if isinstance(sym, list) and sym and isinstance(sym[0], StubFunc):
            return self.stub_value(sym, node, want)
        if isinstance(sym, StubValue):
            if isinstance(node, ast.Name) and sym.module == "sys" and sym.name in ("stdout", "stderr"):
                return Ex(f"py::sys::__{sym.name}__", self.ty(node))   # what it was at the import
            return Ex(sym.cpp, self.ty(node))
        if isinstance(sym, Special):
            return self.special_value(sym, node)
        name = getattr(node, "id", None) or getattr(node, "attr", "?")
        raise self.error(f"'{name}' cannot be used as a value", node)

    def var_name(self, info: VarInfo) -> str:
        """The C++ name of a variable, without reading through its cell."""
        name = info.cpp_name
        if info.kind == "classattr":
            return f"{self.class_ref(info.owner)}::{name}"
        if info.kind != "global" or self.gen.is_local_global(info):
            return name
        return self.global_name(info.owner, name)

    def global_name(self, owner: ModuleInfo, name: str, adl: bool = False) -> str:
        """A module-level name, qualified when something would hide it."""
        hidden = class_has_member(self.cls, name) or (adl and name in self.gen.runtime_names)
        return self.gen.qualify(owner.cpp_namespace, name, self.module.cpp_namespace, hidden)

    def place(self, info: VarInfo) -> Ex:
        """The variable as something that can be assigned to."""
        name = self.var_name(info)
        if info.needs_cell:
            return Ex(f"*{name}", slot(info.var), P_UNARY)
        native = info in self.gen.native
        return Ex(name, slot(info.var), raw=native, native=native)

    def read_var(self, info: VarInfo) -> Ex:
        flag = self.vars.flags.get(info)
        if flag is None:
            return self.place(info)
        if self.func is not None:
            error = (f"py::throw_error<py::UnboundLocalError>(\"cannot access local variable "
                     f"'{info.name}' where it is not associated with a value\")")
        else:
            error = f"py::throw_error<py::NameError>(\"name '{info.name}' is not defined\")"
        if info in self.walrus:             # bound inside this very statement
            place = self.place(info)
            return Ex(f"({flag} ? void() : {error}, {place.code})", place.ty, raw=place.raw, native=place.native)
        self.out.line(f"if (!{flag}) {error};")
        return self.place(info)

    def _x_NamedExpr(self, node: ast.NamedExpr, want: Optional[Type]) -> Ex:
        info = node.target.sym
        place = self.place(info)
        value = self.value(node.value, info.var)
        code = f"({place.code} = {value.code})"
        flag = self.vars.flags.get(info)
        if flag is not None:
            code = f"({place.code} = {value.code}, {flag} = true, {place.code})"
        return Ex(code, place.ty)

    # -- boolean context ---------------------------------------------------
    def truth(self, node: ast.expr) -> Ex:
        """``node`` as a C++ bool."""
        const = getattr(node, "const", None)
        if const is not None:
            return Ex("true" if const else "false", BOOL)
        if isinstance(node, ast.BoolOp):
            is_or = isinstance(node.op, ast.Or)
            if yields(node):
                return self._stepwise(BOOL, [lambda v=v: self.truth(v) for v in node.values],
                                      lambda so_far: self.negate(so_far) if is_or else so_far)
            prec, sign = (P_OR, "||") if is_or else (P_AND, "&&")
            parts = [self.truth(node.values[0])]
            parts += [self.isolated(lambda v=v: self.truth(v), v) for v in node.values[1:]]
            # `a && b` inside `||` gets parentheses: g++ asks for them.
            codes = [p.paren(P_EQ if is_or and p.prec == P_AND else prec) for p in parts]
            return self.steady(Ex(f" {sign} ".join(codes), BOOL, prec))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.negate(self.truth(node.operand))
        return self.truthy(self.expr(node))

    def _stepwise(self, ty: Type, steps: list[Callable[[], Ex]], go_on: Callable[[Ex], Ex]) -> Ex:
        """`a and (yield b)`: each step in an `if` of its own, for C++ has no co_yield in `?:`
        that every compiler gets right."""
        result = Ex(self.names.fresh("tmp"), ty)
        self.out.line(f"{self.types.slot(ty)} {result.code} = {self.types.convert(steps[0](), ty).code};")

        def rest(i: int) -> None:
            if i < len(steps):
                self.out.line(f"if ({go_on(result).code}) {{")
                with self.out.indent():
                    self.out.line(f"{result.code} = {self.types.convert(steps[i](), ty).code};")
                    rest(i + 1)
                self.out.line("}")

        rest(1)
        return result

    def negate(self, ex: Ex) -> Ex:
        for plus, minus in ((" == ", " != "), (" != ", " == ")):
            if ex.prec == P_EQ and ex.code.count(plus) == 1 and "(" not in ex.code \
                    and '"' not in ex.code and minus not in ex.code:
                return Ex(ex.code.replace(plus, minus), BOOL, P_EQ)
        if ex.code.startswith("!") and ex.prec == P_UNARY:
            return Ex(ex.code[1:], BOOL)
        return Ex(f"!{ex.paren(P_UNARY)}", BOOL, P_UNARY)

    def truthy(self, ex: Ex) -> Ex:
        if ex.void:
            ex = self.types.convert(ex, NONE)
        if ex.ty is BOOL:
            return ex
        if ex.ty in _NUMBERS:
            return Ex(f"{ex.paren(P_EQ + 1)} != 0", BOOL, P_EQ)
        cls = self.user_class(ex.ty)
        if cls is not None and not self._may_be_falsy(cls):
            return Ex(f"!py::is_none({ex.code})", BOOL, P_UNARY)
        return Ex(f"py::truthy({ex.code})", BOOL)

    @staticmethod
    def _may_be_falsy(cls: ClassInfo) -> bool:
        family = [cls, *cls.all_subclasses()]
        return cls.is_enum or cls.is_namedtuple or any(
            c.find_method("__bool__") or c.find_method("__len__") or any(
                b.is_stub and not b.is_object and not b.is_exception for b in c.mro)
            for c in family)

    # -- operators ---------------------------------------------------------
    def _x_BoolOp(self, node: ast.BoolOp, want: Optional[Type]) -> Ex:
        ty = self.ty(node)
        if ty is BOOL and all(self.ty(v) is BOOL for v in node.values):
            return self.truth(node)
        ty = slot(ty)
        is_or = isinstance(node.op, ast.Or)
        if yields(node):
            return self._stepwise(ty, [lambda v=v: self.value(v, ty, explicit=True) for v in node.values],
                                  lambda so_far: self.negate(self.truthy(so_far)) if is_or else self.truthy(so_far))

        def chain(values: list[ast.expr]) -> Ex:
            head, rest = values[0], values[1:]
            if not rest:
                return self._as_declared(self.value(head, ty, explicit=True), head)
            first = self._as_declared(self.expr(head), head)
            if not isinstance(head, (ast.Name, ast.Constant)) or first.void:
                first = self.temp(first)
            test = self.truthy(first)
            this = self.types.convert(first, ty, explicit=True)
            other = self.isolated(lambda: chain(rest), rest[0])
            yes, no = (this, other) if is_or else (other, this)
            return Ex(f"{test.paren(P_OR)} ? {yes.paren(P_COND + 1)} : {no.paren(P_COND)}",
                      ty, P_COND)

        return chain(node.values)

    def _x_IfExp(self, node: ast.IfExp, want: Optional[Type]) -> Ex:
        const = getattr(node, "const", None)
        if const is not None:
            return self.expr(node.body if const else node.orelse, want)
        ty = slot(self.ty(node))
        test = self.truth(node.test)
        if yields(node):                    # an ordinary `if`, see _stepwise()
            result = Ex(self.names.fresh("tmp"), ty)
            self.out.line(f"{self.types.slot(ty)} {result.code}{needs_init(ty)};")
            for head, part in ((f"if ({test.code}) {{", node.body), ("} else {", node.orelse)):
                self.out.line(head)
                with self.out.indent():
                    self.out.line(f"{result.code} = {self.value(part, ty).code};")
            self.out.line("}")
            return result

        def branch(part: ast.expr) -> Ex:
            return self.isolated(lambda: self.expr(part, ty), part)

        yes, no = branch(node.body), branch(node.orelse)
        raw = yes.raw and no.raw and not isinstance(ty, FuncT) and yes.ty is no.ty is ty
        if not raw:
            alike = self.types.same(yes.ty, ty) and self.types.same(no.ty, ty)
            explicit = not alike or isinstance(ty, FuncT)
            yes = self._as_declared(self.types.convert(yes, ty, explicit and not yes.void), node.body)
            no = self._as_declared(self.types.convert(no, ty, explicit and not no.void), node.orelse)
        return Ex(f"{test.paren(P_OR)} ? {yes.paren(P_COND + 1)} : {no.paren(P_COND)}",
                  ty, P_COND, raw=raw, native=raw and (yes.native or no.native))

    def _as_declared(self, ex: Ex, part: ast.expr) -> Ex:
        """`s.split() if x else [1]`: split() makes a List<Str> even where the program needs a
        List<Any>.  A variable converts it; both sides of `?:` have to agree by themselves."""
        self._keep_type(part, slot(ex.ty))
        call = getattr(part, "call", None)
        made = isinstance(part, ast.Subscript) and isinstance(part.slice, ast.Slice) \
            or call is not None and call.kind in ("stub_func", "stub_method")
        if made and isinstance(ex.ty, Con) and any(type_of(a) in (ANY, FLOAT) for a in ex.ty.args):
            return Ex(f"{self.types.slot(ex.ty)}({ex.code})", ex.ty)
        return ex

    def _x_UnaryOp(self, node: ast.UnaryOp, want: Optional[Type]) -> Ex:
        if isinstance(node.op, ast.Not):
            return self.truth(node)
        value = const_int(node)
        if value is not None:
            return constant(value)
        if getattr(node, "op_call", None) is not None:
            return self.dunder(node.op_call.func, node.operand, [], node)
        ex = (self.boxed if getattr(node, "dynamic", False) else self.own)(node.operand)
        ty = self.ty(node)
        if isinstance(node.op, ast.USub) and ex.ty in (INT, FLOAT, ANY):
            return Ex(f"-{ex.paren(P_UNARY + (ex.code[0] == '-'))}", ty, P_UNARY, raw=ex.raw, native=ex.native)
        name = {ast.USub: "neg", ast.UAdd: "pos", ast.Invert: "invert"}[type(node.op)]
        if isinstance(ex.ty, Con) or ex.ty is ANY:
            return self.types.convert(Ex(f"py::{name}({ex.code})", ANY), ty)
        return Ex(f"py::{name}({ex.code})", ty)

    def _x_BinOp(self, node: ast.BinOp, want: Optional[Type]) -> Ex:
        call = getattr(node, "op_call", None)
        if call is not None:
            return self.binary_dunder(call, node.left, node.right, node)
        if getattr(node, "inplace", False):                   # x.n += 1 through __setattr__
            left, right = self.operands([(n, lambda n=n: self.boxed(n)) for n in (node.left, node.right)])
            return Ex(f"[&] {{ py::Any place = {left.code}; py::inplace_binop(py::BinOp::{OPERATORS[type(node.op)]}, place, "
                      f"{right.code}); return place; }}()", ANY)
        emit = self.boxed if getattr(node, "dynamic", False) else self.own
        left, right = self.operands([(node.left, lambda: emit(node.left)),
                                     (node.right, lambda: emit(node.right))])
        if getattr(node, "native", False) and left.raw and right.raw:
            sign, prec = NATIVE[type(node.op)]
            tight = prec + 1 if prec >= P_ADD else P_UNARY                # g++ asks for `(a + b) & c`
            return Ex(f"{left.paren(prec if prec >= P_ADD else tight)} {sign} {right.paren(tight)}", INT, prec,
                      raw=True, native=True)
        return self.binary(node.op, left, right, self.ty(node),
                           is_number(node.right) and self.ty(node.left) is FLOAT)

    def _typed_result(self, ex: Ex, operands: tuple[Ex, ...]) -> Ex:
        """An operator with a py::Any operand gives a py::Any in C++."""
        if ANY in [o.ty for o in operands] and ex.ty is not ANY:
            return self.types.convert(Ex(ex.code, ANY, ex.prec), ex.ty)
        return ex

    def binary(self, op: ast.operator, left: Ex, right: Ex, ty: Type,
               plain_division: bool = False) -> Ex:
        """A runtime operator applied to two evaluated operands."""
        left, right = (Ex(f"py::cast<py::Str>({e.code})", STR) if isinstance(e.ty, InstT) and not e.ty.cls.is_stub
                       and e.ty.cls.value_kind == "str" and not e.ty.cls.is_enum else e for e in (left, right))
        if type(op) in _INFIX or (isinstance(op, ast.Div) and plain_division):
            sign, prec = _INFIX.get(type(op), ("/", P_MUL))
            builtin = [e.raw or e.ty is BOOL for e in (left, right)]
            if all(builtin):
                kind = INT if left.ty is BOOL else left.ty
                left = Ex(f"{self.types.cpp(kind)}({left.code})", kind)
            elif isinstance(op, ast.Mult):          # no operator for "ab" * n
                left, right = (Ex(f"py::Str({e.code})", STR) if e.raw and e.ty is STR else e
                               for e in (left, right))
            return self._typed_result(
                Ex(f"{left.paren(prec)} {sign} {right.paren(prec + 1)}", ty, prec), (left, right))
        name = _FUNCS[type(op)]
        if isinstance(op, ast.Pow) and ty is INT:
            name = "ipow"
            left, right = (self.types.convert(e, INT) if isinstance(e.ty, InstT) else e   # an IntEnum member
                           for e in (left, right))
        if left.raw and right.raw:
            left = self.types.convert(left, left.ty, explicit=True)
        return self._typed_result(Ex(f"py::{name}({left.code}, {right.code})", ty), (left, right))

    def dunder(self, func: FuncInfo, recv: ast.expr, args: list[ast.expr],
               node: ast.AST) -> Ex:
        """A user-defined operator method called with positional operands."""
        if len(func.params) < len(args):
            raise self.error(f"{func.qualname}() takes too few parameters", node)
        parts = [(recv, lambda: self.method_receiver(recv, func))]
        for param, arg in zip(func.params, args):
            parts.append((arg, lambda a=arg, p=param: self.value(a, p.info.var)))
        target, *values = self.operands(parts, receiver=True)
        code = f"{target.code}{func.cpp_name}({', '.join(v.code for v in values)})"
        return self.call_result(code, func)

    def binary_dunder(self, call, left: ast.expr, right: ast.expr, node: ast.AST) -> Ex:
        if not call.reflected:
            return self.dunder(call.func, left, [right], node)
        # b.__radd__(a): Python still evaluates a first.
        param = call.func.params[0].info.var
        first, target = self.operands([
            (left, lambda: self.value(left, param)),
            (right, lambda: self.method_receiver(right, call.func))])
        return self.call_result(f"{target.code}{call.func.cpp_name}({first.code})", call.func)

    def call_result(self, code: str, func: FuncInfo) -> Ex:
        """The value of a call to a user function."""
        if func.is_generator:
            return Ex(code, func.ret.type)
        if func.ret.type is NONE:
            return Ex(code, NONE, void=True)
        native = func in self.gen.ranges.results
        return Ex(code, slot(func.ret), raw=native, native=native)

    def _x_Compare(self, node: ast.Compare, want: Optional[Type]) -> Ex:
        calls = getattr(node, "op_calls", None) or [None] * len(node.ops)
        if len(node.ops) == 1:
            return self.compare(node.ops[0], node.left, node.comparators[0], calls[0], node)
        # a < b < c: middle operands are evaluated once, later ones only if needed.
        operands = [node.left, *node.comparators]
        if yields(node):
            done = [self.temp(self.own(node.left))]

            def link(i: int) -> Ex:
                done.append(self.temp(self.own(operands[i + 1])))
                return self.compare(node.ops[i], operands[i], operands[i + 1], calls[i], node, (done[i], done[i + 1]))

            return self._stepwise(BOOL, [lambda i=i: link(i) for i in range(len(node.ops))], lambda so_far: so_far)
        done = [self.expr(node.left) if self._simple(node.left)
                else self.temp(self.own(node.left))]

        def step(i: int) -> Ex:
            right = operands[i + 1]
            last = i == len(node.ops) - 1
            ex = self.own(right)
            if not last and not self._simple(right):
                ex = self.temp(ex)
            done.append(ex)
            test = self.compare(node.ops[i], operands[i], right, calls[i], node,
                                (done[i], done[i + 1]))
            if last:
                return test
            rest = self.isolated(lambda: step(i + 1), node)
            return Ex(f"{test.paren(P_AND)} && {rest.paren(P_AND)}", BOOL, P_AND)

        return step(0)

    def _simple(self, node: ast.expr) -> bool:
        """Can the code of this expression be repeated?"""
        if isinstance(node, ast.Constant) or const_int(node) is not None:
            return True
        return isinstance(node, ast.Name) and not self.gen.effects.of(node).reads

    def compare(self, op: ast.cmpop, left: ast.expr, right: ast.expr, call, node: ast.AST,
                done: Optional[tuple[Ex, Ex]] = None) -> Ex:
        if isinstance(op, (ast.Is, ast.IsNot)):
            typed = self._type_comparison(op, left, right)
            if typed is not None:
                return typed
            self._enum_objects(left, right)
            return self._identity(op, left, right, done)
        if isinstance(op, (ast.In, ast.NotIn)):
            self._enum_objects(left)
            ex = self._type_among(left, right) or self._membership(left, right, call, node, done)
            return self.negate(ex) if isinstance(op, ast.NotIn) else ex
        sign, name, prec = _COMPARE[type(op)]
        if call is not None and prec == P_REL and done is None:
            return self.truthy(self.binary_dunder(call, left, right, node))
        typed = self._type_comparison(op, left, right)
        if typed is not None:
            return typed
        self._enum_objects(left, right)
        emit = self.boxed if getattr(node, "dynamic", False) else self.own
        a, b = done or self.operands([(left, lambda: emit(left)), (right, lambda: emit(right))])
        if a.raw and b.raw and not ((a.native or b.native) and a.ty is b.ty is INT):
            a = self.types.convert(a, a.ty, explicit=True)
        if any(isinstance(e.ty, Con) and e.ty.cls.elementwise for e in (a, b)):
            result = next(e.ty for e in (a, b) if isinstance(e.ty, Con) and e.ty.cls.elementwise)
            made = Ex(f"py::numpy::{_ELEMENTWISE[name]}({a.code}, {b.code})", result)
            return made if len(getattr(node, "ops", [op])) == 1 else self.truthy(made)
        if ANY in (a.ty, b.ty) and isinstance(node, ast.Compare) and self.ty(node) is ANY:
            return Ex(f"py::numpy::compare(py::numpy::Op::{name.capitalize()}, {a.code}, {b.code})", ANY)
        ty = BOOL
        if self.types.same(a.ty, b.ty) or (a.ty in _NUMBERS and b.ty in _NUMBERS):
            return Ex(f"{a.paren(prec + 1)} {sign} {b.paren(prec + 1)}", ty, prec)
        return Ex(f"py::{name}({a.code}, {b.code})", ty)

    def _enum_objects(self, *operands: ast.expr) -> None:
        """`kind is Color`: here an enum class is itself, not the members it goes through."""
        for operand in operands:
            t = self.ty(operand)
            if isinstance(t, ClassT) and not t.cls.is_stub and t.cls.is_enum:
                operand.ty = ANY                              # type: ignore[attr-defined]

    def _identity(self, op: ast.cmpop, left: ast.expr, right: ast.expr,
                  done: Optional[tuple[Ex, Ex]]) -> Ex:
        a, b = done or self.operands([(left, lambda: self.own(left)),
                                      (right, lambda: self.own(right))])
        for one, other in ((a, b), (b, a)):
            if one.code == "py::None":
                ex = Ex(f"py::is_none({other.code})", BOOL)
                break
        else:
            if self.is_tuple(a.ty) and self.is_tuple(b.ty):
                raise self.error("`is` between tuples is not supported: in C++ they are plain values "
                                 "without an identity", left, "compare them with `==`")
            ex = Ex(f"py::is_({a.code}, {b.code})", BOOL)
        return self.negate(ex) if isinstance(op, ast.IsNot) else ex

    @staticmethod
    def is_tuple(t: Type) -> bool:
        return isinstance(t, TupleT) or isinstance(t, Con) and t.cls.name == "tuple"

    def _membership(self, item: ast.expr, container: ast.expr, call, node: ast.AST,
                    done: Optional[tuple[Ex, Ex]]) -> Ex:
        holder = self.ty(container)
        if isinstance(holder, ClassT) and holder.cls.is_enum:
            return Ex(f"{self.class_ref(holder.cls)}::py_contains_value({self.own(item).code})",
                      BOOL)
        if done is None and call is not None:
            func = call.func
            a, target = self.operands([
                (item, lambda: self.value(item, func.params[0].info.var)),
                (container, lambda: self.method_receiver(container, func))])
            return self.truthy(self.call_result(f"{target.code}{func.cpp_name}({a.code})", func))
        if done is None and self._simple(item) and isinstance(item, ast.Name) \
                and isinstance(container, (ast.Tuple, ast.List, ast.Set)) \
                and 1 <= len(container.elts) <= 4:
            ty = self.ty(item)
            if ty in (INT, STR) and all(isinstance(e, ast.Constant) and self.ty(e) is ty
                                        for e in container.elts):
                name = self.expr(item).paren(P_EQ + 1)
                tests = [f"{name} == {self.expr(e).code}" for e in container.elts]
                return Ex(" || ".join(tests), BOOL, P_OR if len(tests) > 1 else P_EQ)
        a, b = done or self.operands([(item, lambda: self.own(item)),
                                      (container, lambda: self.own(container))])
        return Ex(f"py::contains({b.code}, {a.code})", BOOL)

    # -- displays ----------------------------------------------------------
    def _x_List(self, node: ast.List, want: Optional[Type]) -> Ex:
        return self._display(node, node.elts, "list")

    def _x_Set(self, node: ast.Set, want: Optional[Type]) -> Ex:
        return self._display(node, node.elts, "set")

    def _display(self, node: ast.expr, elts: list[ast.expr], kind: str) -> Ex:
        ty = self.ty(node)
        if not isinstance(ty, Con):
            raise self.error(f"internal: {kind} display of type {ty!r}", node)
        name = self.types.cpp(ty)
        if not elts:
            return Ex(f"{name}::make()", ty)
        if any(isinstance(e, ast.Starred) for e in elts):
            return self._starred_display(elts, ty)
        items = self.operands([(e, lambda e=e: self.item(e, ty.args[0])) for e in elts],
                              ordered=True)
        text = ", ".join(i.code for i in items)
        if kind == "set" and len(elts) > 2 and all(isinstance(e, ast.Constant) for e in elts):
            return Ex(f"{name}::constants({{{text}}})", ty)     # CPython's order for these
        return Ex(f"{name}{{{text}}}", ty)

    def item(self, node: ast.expr, ty: TypeLike) -> Ex:
        """An element of a braced list; nested displays drop their type name."""
        ty = slot(ty)
        ex = self.value(node, ty)
        prefix = self.types.cpp(ty)
        nested = isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict))
        if nested and ex.code.startswith(prefix + "{") and ex.code != prefix + "{}":
            return Ex(ex.code[len(prefix):], ty)
        return ex

    def _starred_display(self, elts: list[ast.expr], ty: Con) -> Ex:
        """[*a, b, *c] built step by step."""
        out = self.names.fresh("items")
        with self.capture() as buffer:
            self.out.line(f"auto {out} = {self.types.cpp(ty)}::make();")
            grow, add = ("extend", "append") if ty.cls.name == "list" else ("update", "add")
            for elt in elts:
                if isinstance(elt, ast.Starred):
                    items = self.expr(elt.value)
                    items = self.types.convert(items, items.ty, explicit=items.raw)
                    self.out.line(f"{out}.{grow}({items.code});")
                else:
                    self.out.line(f"{out}.{add}({self.value(elt, ty.args[0]).code});")
        self._no_yield(*elts)
        return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ty)

    def _no_yield(self, *nodes: ast.AST) -> None:
        """C++ cannot suspend inside a lambda.  (A nested generator is a function of its own.)"""
        node = next((n for n in nodes if yields(n)), None)
        if node is not None:
            raise self.error("yield is not supported inside this expression", node,
                             "assign the yielded value to a variable first")

    def _x_Tuple(self, node: ast.Tuple, want: Optional[Type]) -> Ex:
        ty = self.ty(node)
        if isinstance(want, TupleT) and len(want.elems) == len(node.elts):
            ty = want
        if any(isinstance(e, ast.Starred) for e in node.elts) or isinstance(ty, Con):
            if not isinstance(ty, Con):
                raise self.error("a tuple display with * has no fixed length here", node)
            if not node.elts:
                return Ex(f"{self.types.cpp(ty)}::make()", ty)
            if any(isinstance(e, ast.Starred) for e in node.elts):
                items = self._starred_display(node.elts, Con(self._list_class(node), ty.args))
                return Ex(f"{self.types.cpp(ty)}::make({items.code})", ty)
            elems = [ty.args[0]] * len(node.elts)
        elif isinstance(ty, TupleT):
            elems = list(ty.elems)
        else:
            raise self.error(f"internal: tuple display of type {ty!r}", node)
        items = self.operands([(e, lambda e=e, t=t: self.value(e, t))
                               for e, t in zip(node.elts, elems)], ordered=True, lent=True)
        return Ex(f"{self.types.cpp(ty)}{{{', '.join(i.code for i in items)}}}", ty)

    def _list_class(self, node: ast.AST) -> StubClass:
        found = getattr(self.gen, "list_class", None)
        if found is None:
            raise self.error("internal: the list class is unknown", node)
        return found

    def _x_Dict(self, node: ast.Dict, want: Optional[Type]) -> Ex:
        ty = self.ty(node)
        if not isinstance(ty, Con):
            raise self.error(f"internal: dict display of type {ty!r}", node)
        name = self.types.cpp(ty)
        if not node.keys:
            return Ex(f"{name}::make()", ty)
        key_ty, value_ty = ty.args[:2]
        if any(k is None for k in node.keys):
            out = self.names.fresh("items")
            with self.capture() as buffer:
                self.out.line(f"auto {out} = {name}::make();")
                for key, value in zip(node.keys, node.values):
                    if key is None:
                        known = self.ty(value) not in (ANY, NONE)
                        self.out.line(f"{out}.{'update' if known else 'spread'}({self.own(value).code});")
                        continue
                    k, v = self.operands([(key, lambda: self.value(key, key_ty)),
                                          (value, lambda: self.value(value, value_ty))])
                    self.out.line(f"{out}.set({k.code}, {v.code});")
            self._no_yield(node)
            return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ty)
        parts = []
        for key, value in zip(node.keys, node.values):
            parts.append((key, lambda k=key: self.item(k, key_ty)))
            parts.append((value, lambda v=value: self.item(v, value_ty)))
        done = self.operands(parts, ordered=True, lent=True)
        pairs = [f"{{{done[i].code}, {done[i + 1].code}}}" for i in range(0, len(done), 2)]
        if len(", ".join(pairs)) > 70 or "\n" in "".join(pairs):
            body = "\n".join("    " + p.replace("\n", "\n    ") + "," for p in pairs)
            return Ex(f"{name}{{\n{body}\n}}", ty)
        return Ex(f"{name}{{{', '.join(pairs)}}}", ty)

    # -- subscripts --------------------------------------------------------
    def _x_Subscript(self, node: ast.Subscript, want: Optional[Type]) -> Ex:
        call = getattr(node, "op_call", None)
        if call is not None:
            return self.dunder(call.func, node.value, [node.slice], node)
        base = self.ty(node.value)
        ty = self.ty(node)
        if isinstance(base, ClassT) and base.cls.is_enum:
            return Ex(f"{self.class_ref(base.cls)}::py_from_name({self.value(node.slice, STR).code})",
                      InstT(base.cls))
        if isinstance(base, Con) and base.cls.elementwise:
            array, key = self.operands([(node.value, lambda: self.own(node.value)), (node.slice, lambda: self.own(node.slice))])
            key = self.types.convert(key, key.ty, explicit=True) if key.raw else key
            return Ex(f"py::index({array.code}, {key.code})", ty)
        if isinstance(node.slice, ast.Slice):
            return self._slice(node, base, ty)
        index = const_int(node.slice)
        cls = self.user_class(base)
        if cls is not None and cls.is_namedtuple and index is not None:
            fields = cls.dataclass_fields
            if not -len(fields) <= index < len(fields):
                raise self.error("tuple index out of range", node)
            info = fields[index].info
            return Ex(f"{self.receiver(node.value)}->{info.cpp_name}", slot(info.var))
        if isinstance(base, TupleT) and index is not None:
            size = len(base.elems)
            if not -size <= index < size:
                raise self.error("tuple index out of range", node)
            tup = self.own(node.value)
            return Ex(f"py::get<{index % size}>({tup.code})", slot(base.elems[index]))
        either = getattr(node, "dynamic", False) and base not in (ANY, NONE)   # a number or a slice
        parts = [(node.value, lambda: self.own(node.value)),
                 (node.slice, lambda: self.value(node.slice, ANY) if either else self._index(node.slice, base))]
        by_function = isinstance(base, TupleT) or cls is not None or isinstance(base, Con) and base.cls.is_ref
        target, key = self.operands(parts, receiver=not by_function)
        if either or self._is_slice_object(node.slice):
            boxed = self.types.convert(target, ANY, explicit=True)
            return Ex(f"{boxed.paren(P_PRIMARY)}.getitem({key.code})", ANY)
        elem = self._element_type(base, ty)
        if by_function:
            return Ex(f"py::index({target.code}, {key.code})", ty)
        target = self.types.convert(target, target.ty, explicit=target.raw)
        return Ex(f"{target.paren(P_PRIMARY)}[{key.code}]", elem)

    def _x_Slice(self, node: ast.Slice, want: Optional[Type]) -> Ex:
        """a[1:2] for a user's __getitem__: a slice object."""
        bounds = [node.lower, node.upper, node.step]
        done = self.operands([(b, (lambda b=b: self.value(b, ANY)) if b is not None
                               else (lambda: Ex("py::None", NONE))) for b in bounds])
        return Ex(f"py::make<py::Slice>({', '.join(d.code for d in done)})", self.ty(node))

    def _is_slice_object(self, node: ast.expr) -> bool:
        ty = self.ty(node)
        return isinstance(ty, Con) and ty.cls.name == "slice"

    def _index(self, node: ast.expr, base: Type) -> Ex:
        """A subscript converted to what the container takes as index or key."""
        if self._is_slice_object(node):
            return self.value(node, ANY)
        if isinstance(base, Con) and base.cls.name in ("list", "tuple", "range", "deque", "bytes",
                                                       "bytearray", "memoryview"):
            return self.value(node, INT)
        if base is STR:
            return self.own(node) if self.ty(node) is ANY else self.value(node, INT)
        ex = self.own(node)
        kind = ex.ty.cls.value_kind if isinstance(ex.ty, InstT) and not ex.ty.cls.is_stub else None
        if kind and isinstance(base, Con) and len(base.args) == 2:       # {3: "x"}[Level.LOW]
            key = slot(base.args[0])
            if key is (INT if kind == "int" else STR):
                return self.types.convert(ex, key)
        return ex

    @staticmethod
    def _element_type(base: Type, fallback: Type) -> Type:
        """The slot type of an element: what C++ gives before narrowing."""
        if isinstance(base, Con) and base.args:
            names = [m.name for m in base.cls.mro]
            if base.cls.name in ("list", "tuple", "deque"):
                return slot(base.args[0])
            if base.cls.name == "Counter":
                return INT
            if "dict" in names and len(base.args) == 2:
                return slot(base.args[1])
        if base is ANY:
            return ANY
        if isinstance(base, Con) and base.cls.name in ("bytes", "bytearray", "memoryview"):
            return INT
        return slot(fallback)

    def slice_args(self, node: ast.Slice) -> list[str]:
        """Slice bounds as arguments; trailing omitted ones are dropped."""
        bounds = [node.lower, node.upper, node.step]
        while len(bounds) > 1 and bounds[-1] is None:
            bounds.pop()
        def bound(b: Optional[ast.expr]) -> Ex:
            if b is None:
                return Ex("py::None", NONE)
            if isinstance(self.ty(b), (InstT, Con)):          # an IntEnum, or it has __index__
                return self.types.convert(self.expr(b), ANY, explicit=True)
            return self.own(b)

        return [d.code for d in self.operands([(b, lambda b=b: bound(b)) for b in bounds])]

    def _slice(self, node: ast.Subscript, base: Type, ty: Type) -> Ex:
        if isinstance(base, TupleT):
            return self._tuple_slice(node, base, ty)
        if isinstance(base, InstT) and base.cls.is_namedtuple and "__iter__" not in base.cls.methods:
            fields = TupleT(tuple(p.info.var for p in base.cls.stored_fields))
            return self._tuple_slice(node, fields, ty, Ex(f"{self.receiver(node.value)}->__iter__()", fields))
        if isinstance(base, InstT):
            raise self.error("slicing an object of a user class is not supported", node)
        slice_ = node.slice
        parts = [slice_.lower, slice_.upper, slice_.step]
        if any(p is not None and self.gen.effects.of(p).writes for p in parts):
            target = self.temp(self.own(node.value))
        else:
            target = self.own(node.value)
        target = self.types.convert(target, target.ty, explicit=target.raw)
        return Ex(f"{target.paren(P_PRIMARY)}.slice({', '.join(self.slice_args(slice_))})", ty)

    def _tuple_slice(self, node: ast.Subscript, base: TupleT, ty: Type, made: Optional[Ex] = None) -> Ex:
        tup = made or self.own(node.value)
        bounds = [node.slice.lower, node.slice.upper, node.slice.step]
        values = [const_int(b) for b in bounds]
        if any(b is not None and v is None for b, v in zip(bounds, values)):
            return Ex(f"py::cast<{self.types.cpp(ty)}>({tup.code})"
                      f".slice({', '.join(self.slice_args(node.slice))})", ty)
        picked = list(range(len(base.elems)))[slice(*values)]
        if made or not isinstance(node.value, ast.Name):
            tup = self.temp(tup)
        items = []
        targets = (ty.elems if isinstance(ty, TupleT) else ty.args * len(picked))
        for i, target in zip(picked, targets):
            part = Ex(f"py::get<{i}>({tup.code})", slot(base.elems[i]))
            items.append(self.types.convert(part, target).code)
        if not picked and isinstance(ty, Con):
            return Ex(f"{self.types.cpp(ty)}::make()", ty)
        return Ex(f"{self.types.cpp(ty)}{{{', '.join(items)}}}", ty)

    # -- attributes --------------------------------------------------------
    def _x_Attribute(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        if node.attr in ("__name__", "__qualname__"):
            subject = self._type_subject(node.value)
            if subject is not None:
                call = "type_name" if node.attr == "__name__" else "type_qualname"
                return Ex(f"py::{call}({self.own(subject).code})", STR)
        access = getattr(node, "access", None)
        handler = getattr(self, f"_attr_{access}", None)
        if handler is None:
            raise self.error(f"attribute '{node.attr}' cannot be used here", node)
        return handler(node, want)

    def is_self(self, node: ast.expr) -> bool:
        return getattr(node, "is_self", False) and self.self_expr == "this"

    def member(self, recv: ast.expr, name: str) -> str:
        """``recv.name`` for a member of a user class."""
        if self.is_self(recv):
            return f"this->{name}" if self._hidden(name) else name
        return f"{self.receiver(recv)}->{name}"

    def _hidden(self, name: str) -> bool:
        """Does a local variable or parameter hide this member?"""
        func = self.func
        while func is not None:
            if any(info.cpp_name == name for info in func.locals.values()):
                return True
            func = func.parent
        return name in self.comp_names

    def _attr_field(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        return self.shown_value(self._field_place(node), node.sym)

    @staticmethod
    def shown_value(place: Ex, info: VarInfo) -> Ex:
        return Ex(f"{place.code}.get()", place.ty) if info.inherits else place

    def attribute_place(self, node: ast.Attribute, change: bool = False) -> Ex:
        """An attribute as something that can be assigned to, or changed in place."""
        kind = getattr(node, "access", None)
        if kind not in ("field", "classattr") or not node.sym.inherits:
            return self._x_Attribute(node, None)
        place = self._field_place(node) if kind == "field" else self._classattr_place(node)
        return Ex(f"{place.code}.own()", place.ty) if change else place

    def _field_place(self, node: ast.Attribute) -> Ex:
        return Ex(self.member(node.value, node.sym.cpp_name), slot(node.sym.var))

    def _attr_classattr(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        info: VarInfo = node.sym
        via_class = isinstance(getattr(node.value, "sym", None), ClassInfo)
        static_self = (getattr(node.value, "is_self", False) and self.func is not None
                       and self.func.kind == "classmethod")
        if info.overridden and not via_class and not static_self:
            return Ex(self.member(node.value, info.cpp_name + "_value()"), slot(info.var))
        return self.shown_value(self._classattr_place(node), info)

    def _classattr_place(self, node: ast.Attribute) -> Ex:
        info: VarInfo = node.sym
        if self.is_self(node.value) and not self._hidden(info.cpp_name):
            return Ex(info.cpp_name, slot(info.var))
        return Ex(f"{self.class_ref(info.owner)}::{info.cpp_name}", slot(info.var))

    def _attr_property(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        prop: PropertyInfo = node.sym
        code = f"{self.member(node.value, cpp_ident(prop.name))}()"
        return self.call_result(code, prop.getter)

    def _attr_module(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        sym = node.sym
        return self.symbol(sym, node, want)

    def _attr_super(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        """super().name for a property."""
        if not isinstance(node.sym, PropertyInfo):
            raise self.error("super() can only be used to call a method or read a property", node)
        getter = node.sym.getter
        prefix = "" if self.self_expr == "this" else f"{self.self_expr}->"
        return self.call_result(f"{prefix}{self.class_ref(getter.cls)}::{getter.cpp_name}()", getter)

    def _attr_enum_member(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        info: VarInfo = node.sym
        return Ex(f"{self.class_ref(info.owner)}::{info.cpp_name}", InstT(info.owner))

    def _attr_stubattr(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        sym = node.sym[0] if isinstance(node.sym, list) else node.sym
        base = self.ty(node.value)
        arrow = "->" if self._is_ref(base) else "."
        if isinstance(sym, StubFunc):
            if sym.is_static:                                 # date.max
                return Ex(f"{sym.cpp}()", self.ty(node))
            if "::" in sym.cpp:
                return Ex(f"{sym.cpp}({self.own(node.value).code})", self.ty(node))
            if self.is_self(node.value):
                return Ex(f"{sym.cpp}()", self.ty(node))
            return Ex(f"{self.receiver(node.value)}{arrow}{sym.cpp}()", self.ty(node))
        name = sym if isinstance(sym, str) else cpp_ident(node.attr)
        if self.is_self(node.value):
            return Ex(f"this->{name}" if self._hidden(name) else name, self.ty(node))
        return Ex(f"{self.receiver(node.value)}{arrow}{name}", self.ty(node))

    _attr_stubset = _attr_stubattr                            # read by `rect.x += 1`

    @staticmethod
    def _is_ref(t: Type) -> bool:
        return isinstance(t, InstT) or (isinstance(t, Con) and t.cls.is_ref)

    def _attr_shared(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        """After `isinstance(x, (A, B))`: A's field or B's field, something that can be assigned to."""
        subject = self._x_Name(node.value, None)              # type: ignore[arg-type]
        classes = ", ".join(self.class_ref(cls) for cls, _ in node.sym.parts)
        info = node.sym.parts[0][1]
        return Ex(f"py::either<{classes}>({subject.code}, [](auto& it) -> auto& {{ return it.{info.cpp_name}; }})",
                  slot(info.var))

    def _attr_dynamic(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        target = self.types.convert(self.expr(node.value), ANY, explicit=True)
        found = Ex(f'{target.paren(P_PRIMARY)}.getattr("{node.attr}")', ANY)
        info = getattr(node, "of_kind", None)                 # of a class held in a variable
        return found if info is None else self.types.convert(found, slot(info.var), explicit=True)

    def _attr_special(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        owner = node.value
        if node.attr in ("__name__", "__qualname__"):
            sym = getattr(owner, "sym", None)
            whole = node.attr == "__qualname__"
            if whole and isinstance(sym, (ClassInfo, FuncInfo)):
                return Ex(string_literal(sym.qualname or sym.name), STR, raw=True)
            if isinstance(sym, FuncInfo):                     # self.__run is _A__run
                return Ex(string_literal(sym.qualname.rpartition(".")[2]), STR, raw=True)
            if isinstance(sym, (ClassInfo, StubClass)):
                return Ex(string_literal(sym.name), STR, raw=True)
            stub = sym[0] if isinstance(sym, list) else sym   # overloads
            if isinstance(stub, StubFunc) and stub.cls is None:
                return Ex(string_literal(stub.shown), STR, raw=True)
            if isinstance(self.ty(owner), FuncT):
                return Ex(f"{self.types.convert(self.expr(owner), self.ty(owner), True).code}"
                          + (".qualname()" if whole else ".name()"), STR)
            if isinstance(self.ty(owner), ClassT) and getattr(owner, "is_self", False):
                name = (self.cls.qualname if whole else self.cls.name) if self.cls else "?"
                return Ex(string_literal(name), STR, raw=True)
        base = self.ty(owner)
        if node.attr == "__members__":
            return Ex(f"{self.class_ref(base.cls)}::py_members_by_name()", self.ty(node))
        if node.attr == "_fields":
            names = ", ".join(string_literal(p.name) for p in base.cls.dataclass_fields)
            return Ex(f"{self.types.cpp(self.ty(node))}{{{names}}}", self.ty(node))
        raise self.error(f"the attribute '{node.attr}' is not supported here", node)

    # -- f-strings ---------------------------------------------------------
    def _x_JoinedStr(self, node: ast.JoinedStr, want: Optional[Type]) -> Ex:
        values = node.values
        if all(isinstance(v, ast.Constant) for v in values):
            return Ex(string_literal("".join(v.value for v in values)), STR, raw=True)
        if len(values) == 1 and values[0].format_spec is None and values[0].conversion == -1:
            inner = self.own(values[0].value)
            if inner.ty is STR and isinstance(values[0].value, (ast.Constant, ast.JoinedStr)):
                return inner
            if isinstance(inner.ty, InstT) and not inner.ty.cls.is_enum:
                return Ex(f'py::format({inner.code}, py::Str(""))', STR)    # __format__
            if inner.ty is ANY and any("__format__" in c.methods for c in self.gen.program.classes):
                return Ex(f'py::format({inner.code}, py::Str(""))', STR)
            return Ex(f"py::str({inner.code})", STR)
        template: list[str] = []
        parts = []
        for value in values:
            if isinstance(value, ast.Constant):
                template.append(value.value.replace("{", "{{").replace("}", "}}"))
                continue
            spec, simple = self._format_spec(value.format_spec)
            if len(values) > 1 and self.gen.effects.shows(value.value):  # one after the other
                alone = ast.copy_location(ast.JoinedStr(values=[value]), value)
                template.append("{}")
                parts.append((value, lambda v=alone: self._x_JoinedStr(v, STR)))
            elif simple:
                template.append("{" + _CONVERSIONS[value.conversion] + spec + "}")
                parts.append((value.value, lambda v=value: self.own(v.value)))
            else:
                template.append("{}")
                parts.append((value, lambda v=value: self._dynamic_format(v)))
        args = self.operands(parts)
        code = ", ".join([string_literal("".join(template)), *(a.code for a in args)])
        return Ex(f"py::fmt({code})", STR)

    @staticmethod
    def _format_spec(spec: Optional[ast.expr]) -> tuple[str, bool]:
        if spec is None:
            return "", True
        if all(isinstance(v, ast.Constant) for v in spec.values):
            text = "".join(v.value for v in spec.values)
            return (":" + text if text else ""), "{" not in text and "}" not in text
        return "", False

    def _dynamic_format(self, node: ast.FormattedValue) -> Ex:
        def subject() -> Ex:
            ex = self.own(node.value)
            wrap = {115: "str", 114: "repr", 97: "ascii"}.get(node.conversion)
            return Ex(f"py::{wrap}({ex.code})", STR) if wrap else ex

        subject_ex, spec = self.operands([
            (node.value, subject),
            (node.format_spec, lambda: self._x_JoinedStr(node.format_spec, None))])
        return Ex(f"py::format({subject_ex.code}, {spec.code})", STR)

    def _x_FormattedValue(self, node: ast.FormattedValue, want: Optional[Type]) -> Ex:
        return self._dynamic_format(node)

    def _x_Starred(self, node: ast.Starred, want: Optional[Type]) -> Ex:
        raise self.error("starred expression is not supported here", node)

    # -- yield -------------------------------------------------------------
    def _x_StarItem(self, node: StarItem, want: Optional[Type]) -> Ex:
        """date(*parts): the first item keeps all of them, the others take theirs from there."""
        source = node.source
        whole = isinstance(self.ty(source), TupleT)
        first = node.first
        if not first.unused:                                  # the first of them that is needed
            most = "std::size_t(-1)" if first.most == sys.maxsize else first.most
            first.unused = first.parts
            first.kept = (self.temp(self.own(source)) if whole else self.temp(Ex(
                f"py::star_args<{first.least}, {most}>({self.iterable(source).code}, "
                f"{string_literal(first.called)})", ANY))).code
        first.unused -= 1
        kept = first.kept
        if node.index == StarItem.REST:
            return Ex(f"{kept}.slice(1, py::None)", self.ty(node)) if not whole else \
                Ex(f"{self.types.cpp(self.ty(node))}::make({kept}).slice(1, py::None)", self.ty(node))
        if whole:
            return Ex(f"py::get<{node.index}>({kept})", self.ty(node))
        if node.default is None:
            return Ex(f"{kept}[{node.index}]", self.ty(node))
        default = self.value(node.default, self.ty(node), explicit=True)
        item = f"{self.types.slot(self.ty(node))}({kept}[{node.index}])"
        return Ex(f"({kept}.size() > {node.index} ? {item} : {default.code})",
                  self.ty(node))

    def _x_Yield(self, node: ast.Yield, want: Optional[Type]) -> Ex:
        value = Ex("py::None", NONE)
        if node.value is not None:
            value = self.value(node.value, self.func.yield_var)
        if self._in_try(node):
            return Ex(f"co_yield py::in_try({value.code})", ANY, P_ASSIGN)
        return Ex(f"co_yield {value.paren(P_ASSIGN)}", ANY, P_ASSIGN)

    def _in_try(self, node: ast.expr) -> bool:
        """Is this yield inside a `try` or `with` of the generator?"""
        body = self.func.node
        if not hasattr(body, "guarded_yields"):
            body.guarded_yields = {y for stmt in ast.walk(body)
                                   if isinstance(stmt, (ast.Try, ast.TryStar, ast.With))
                                   for y in ast.walk(stmt)
                                   if isinstance(y, (ast.Yield, ast.YieldFrom))}
        return node in body.guarded_yields

    def _x_YieldFrom(self, node: ast.YieldFrom, want: Optional[Type]) -> Ex:
        source = self.own(node.value).code
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            source = f"py::Str({source})"
        guard = ", /*in_try=*/true" if self._in_try(node) else ""
        code = Ex(f"co_await py::yield_from({source}{guard})", ANY, P_UNARY)
        ty = self.ty(node)
        if getattr(node, "awaits", False) and ty is not ANY and not getattr(node, "unused", False):
            return self.types.convert(code, ty, explicit=True)     # what the coroutine returned
        return code

    def _x_ExceptionClass(self, node: ExceptionClass, want: Optional[Type]) -> Ex:
        return Ex(f"{self.support('type_of')}({self.value(node.value, ANY).code})", ANY)
