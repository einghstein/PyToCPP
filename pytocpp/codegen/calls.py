"""Calls: user functions, methods, constructors, runtime functions, callables as values."""
from __future__ import annotations

import ast
import builtins
import re
from typing import Callable, Optional

from ..model import (BoundArg, CallInfo, ClassInfo, FuncInfo, ParamInfo, StubClass, StubFunc,
                     StubParam)
from ..names import cpp_ident
from ..types import ANY, BOOL, FLOAT, INT, NONE, STR, ClassT, Con, FuncT, InstT, Type, Var, type_of
from .base import EmitterBase
from .context import class_has_member
from .cpptypes import slot
from .literals import string_literal
from .writer import P_PRIMARY, Ex, join_code

Part = tuple[Optional[ast.AST], Callable[[], Ex]]

# Runtime consumers that use up their argument before returning: a generator
# expression passed to them can be computed eagerly.
_EAGER = frozenset("""list tuple set frozenset dict sorted sum min max join extend update deque
Counter union intersection difference issubset issuperset isdisjoint prod fsum mean median
heapify nlargest nsmallest shuffle OrderedDict writelines""".split())
_PRIM_ANN = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR, "Any": ANY}
# What int(), list() and the others make without an argument is what they make of this.
_EMPTY = {"int": "py::Int(0)", "float": "0.0", "bool": "false", "str": 'py::Str("")',
          "dict": "py::Dict<py::Any, py::Any>::make()",
          **dict.fromkeys(("list", "tuple", "set", "frozenset"), "py::List<py::Any>::make()")}


def ann_name(ann: Optional[ast.expr]) -> str:
    """The outermost name of a stub annotation."""
    if isinstance(ann, ast.Subscript):
        ann = ann.value
    return ann.id if isinstance(ann, ast.Name) else ""


class CallMixin(EmitterBase):

    def _x_Call(self, node: ast.Call, want: Optional[Type]) -> Ex:
        call: Optional[CallInfo] = getattr(node, "call", None)
        if call is None:
            raise self.error("internal: unresolved call", node)
        handler = getattr(self, f"_call_{call.kind}", None)
        if handler is None:
            raise self.error(f"internal: unknown call kind '{call.kind}'", node)
        ex = handler(node, call)
        return Ex(f"py::context_manager({ex.code})", ANY) if getattr(node, "manager", False) else ex

    # -- arguments ---------------------------------------------------------
    def user_parts(self, func: Optional[FuncInfo], args: list[BoundArg],
                   node: ast.AST, always: bool = False) -> list[Part]:
        """Arguments for a user function; trailing defaults are left to C++."""
        args = list(args)
        if func is not None and func.generated:               # as for making an object
            func = None
        always = always or (func is not None and self._needs_all_args(func))
        while args and not always and self._omitted(args[-1]):
            if func is not None and args[-1].param.default is not None:
                self._check_same_default(func, args[-1].param, node)
            args.pop()
        return [self._user_part(func, arg, node) for arg in args]

    @staticmethod
    def _omitted(arg: BoundArg) -> bool:
        if arg.param is None:
            return False
        if arg.param.kind in ("vararg", "kwarg"):
            return not arg.items and not arg.kw_items
        return arg.is_default

    def _user_part(self, func: Optional[FuncInfo], arg: BoundArg, node: ast.AST) -> Part:
        param: ParamInfo = arg.param
        target = arg.target if arg.target is not None else param.info.var
        if param.kind == "vararg":
            items = arg.items or []
            tup = type_of(param.info.var)
            holder = ast.Tuple(elts=items, ctx=ast.Load())
            holder.ty = tup                 # type: ignore[attr-defined]
            ast.copy_location(holder, node)
            return holder, lambda: self._vararg(items, holder, tup)
        if param.kind == "kwarg":
            keys = [None if k is None else ast.copy_location(ast.Constant(k), node)
                    for k, _ in arg.kw_items or []]
            holder = ast.Dict(keys=keys, values=[v for _, v in arg.kw_items or []])
            holder.ty = type_of(param.info.var)     # type: ignore[attr-defined]
            for key in keys:
                if key is not None:
                    key.ty = STR
            ast.copy_location(holder, node)
            return holder, lambda: self.expr(holder)
        if arg.is_default:
            return None, lambda: self.default_value(func, param)
        if param.info in self.gen.native:
            return arg.expr, lambda: self._as_int(self.value(arg.expr, target))
        return arg.expr, lambda: self.value(arg.expr, target)

    @staticmethod
    def _as_int(ex: Ex) -> Ex:
        return ex if ex.raw else Ex(f"py::as_int({ex.code})", INT, raw=True, native=True)

    def _vararg(self, items: list[ast.expr], holder: ast.Tuple, tup: Type) -> Ex:
        if len(items) == 1 and isinstance(items[0], ast.Starred):
            inner = self.own(items[0].value)
            if self.types.same(inner.ty, tup):
                return inner
            return Ex(f"{self.types.cpp(tup)}::make({inner.code})", tup)
        return self.expr(holder)

    def default_value(self, func: Optional[FuncInfo], param: ParamInfo) -> Ex:
        """A default argument written out."""
        ty = slot(param.info.var)
        if param.static_default and func is not None and func.kind != "lambda":
            func = func.cloned_from or func
            name = self.static_default_name(func, param)
            if func.cls is not None and func.cls is not self.cls:
                name = f"{self.class_ref(func.cls)}::{name}"
            elif func.kind == "function":
                name = self.global_name(func.module, name)
            return Ex(name, ty)
        return self.value(param.default, ty)

    def needs_factory(self, param: ParamInfo) -> bool:
        """Does a dataclass default use functions or variables of the program?  C++ declares
        them after the class, so such a default becomes a static member function."""
        if not param.default_factory:
            return False
        tree = param.default
        bound = {a.arg for n in ast.walk(tree) if isinstance(n, ast.Lambda)
                 for a in ast.walk(n.args) if isinstance(a, ast.arg)}
        plain = bound | set(dir(builtins)) | {c.name for c in self.gen.program.classes}
        return any(isinstance(n, ast.Name) and n.id not in plain
                   or isinstance(n, ast.Attribute) for n in ast.walk(tree))

    @staticmethod
    def static_default_name(func: FuncInfo, param: ParamInfo) -> str:
        return f"{func.cpp_name.strip('_') or 'init'}_{param.info.cpp_name}_default"

    def _check_same_default(self, func: FuncInfo, param: ParamInfo, node: ast.AST) -> None:
        """C++ takes defaults from the static type, Python from the dynamic one."""
        if func.kind != "method" or not func.is_overridden or func.cls is None:
            return
        index = func.params.index(param)
        for cls in func.cls.all_subclasses():
            other = cls.methods.get(func.name)
            if other is None or index >= len(other.params):
                continue
            theirs = other.params[index].default
            if theirs is None or ast.dump(theirs) != ast.dump(param.default):
                raise self.error(f"{other.qualname}() overrides {func.qualname}() with another "
                                 f"default for '{param.name}'; pass the argument explicitly", node)

    def invoke(self, target: str, parts: list[Part], func: FuncInfo) -> Ex:
        args = self.operands(parts)
        return self.call_result(f"{target}({', '.join(a.code for a in args)})", func)

    # -- user functions ----------------------------------------------------
    def func_name(self, func: FuncInfo) -> str:
        """How to name a function that is called or used as a value."""
        if func.kind == "function":
            return self.global_name(func.module, func.cpp_name, adl=True)
        if func.kind in ("staticmethod", "classmethod") and func.cls is not None:
            if self.cls is not None and func.cls in self.cls.mro \
                    and self.cls.find_method(func.name) is func and not self._hidden(func.cpp_name):
                return func.cpp_name
            return f"{self.class_ref(func.cls)}::{func.cpp_name}"
        return func.cpp_name

    def _call_func(self, node: ast.Call, call: CallInfo) -> Ex:
        func: FuncInfo = call.target
        if func.decorated_as is not None:
            return self.call_value(self.read_var(func.decorated_as), node, call)
        if func.kind in ("staticmethod", "classmethod") and func.is_overridden \
                and call.recv is not None and not isinstance(
                    getattr(call.recv, "sym", None), ClassInfo):
            raise self.error(f"{func.qualname}() is overridden in a subclass and called through "
                             "an instance", node, "call it on the class, or make it a method")
        if func.kind == "method":           # Base.method(self, ...)
            return self._call_unbound(node, call)
        return self.invoke(self.func_name(func), self.user_parts(func, call.args, node), func)

    def _call_unbound(self, node: ast.Call, call: CallInfo) -> Ex:
        func = call.target
        if call.recv is None:
            raise self.error("calling a method through its class needs an instance", node)
        parts: list[Part] = [(call.recv, lambda: self.method_receiver(call.recv, func))]
        recv, *args = self.operands(parts + self.user_parts(func, call.args, node), receiver=True)
        name = f"{self.class_ref(func.cls)}::{func.cpp_name}"
        return self.call_result(f"{recv.code}{name}({', '.join(a.code for a in args)})", func)

    def method_receiver(self, recv: ast.expr, func: FuncInfo) -> Ex:
        """``recv->`` ready to be followed by the method name; empty for self."""
        if self.is_self(recv):
            return Ex("this->" if self._hidden(func.cpp_name) else "", ANY)
        target = Ex(self.receiver(recv) + "->", ANY)
        effects = self.gen.effects
        if effects.frees(func) and effects.lent(recv).reads and not effects.holds_itself(func):
            return self.kept(target)
        return target

    def _call_method(self, node: ast.Call, call: CallInfo) -> Ex:
        func: FuncInfo = call.target
        if func.kind in ("staticmethod", "classmethod"):
            return self._call_func(node, call)
        parts: list[Part] = [(call.recv, lambda: self.method_receiver(call.recv, func))]
        parts += self.user_parts(func, call.args, node)
        recv, *args = self.operands(parts, receiver=True)
        return self.call_result(f"{recv.code}{func.cpp_name}({', '.join(a.code for a in args)})",
                                func)

    def _call_super(self, node: ast.Call, call: CallInfo) -> Ex:
        func: FuncInfo = call.target
        parts = self.user_parts(func, call.args, node, always=bool(call.targets))
        if self.cls is not None and self.cls.virtual_bases and call.targets:
            return self.invoke(self.super_name(self.cls, func), parts, func)
        prefix = "" if self.self_expr == "this" else f"{self.self_expr}->"
        return self.invoke(f"{prefix}{self.class_ref(func.cls)}::{func.cpp_name}", parts, func)

    def _call_matched(self, node: ast.Call, call: CallInfo) -> Ex:
        """super().f(*args, **options) and Base.f(self, **options)"""
        func: FuncInfo = call.target
        name, before = f"{self.class_ref(func.cls)}::{func.cpp_name}", ""
        if getattr(node.func, "access", None) == "super":
            if self.cls is not None and self.cls.virtual_bases and call.targets:
                name = self.super_name(self.cls, func)
            elif self.self_expr != "this":
                name = f"{self.self_expr}->{name}"
        else:                                                 # Base.f(x, ...): x is not an argument
            node = ast.copy_location(ast.Call(node.func, node.args[1:], node.keywords), node)
            if not self.is_self(call.recv):
                if any(self.gen.effects.of(a).writes for a in [*node.args, *(k.value for k in node.keywords)]):
                    raise self.error("the arguments of this call must not change anything", node,
                                     "compute them on a line of their own")
                before = self.temp(self.own(call.recv)).code
                name = f"{before}->{name}"
        code = self.bound_call(func, name, self.args_object(node).code)
        return Ex(code, ANY, void=func.name == "__init__")

    @staticmethod
    def super_name(cls: ClassInfo, func: FuncInfo) -> str:
        """The virtual method that continues after ``cls`` in the real MRO."""
        return f"super_{cls.cpp_name}_{func.cpp_name.strip('_')}"

    def _call_super_stub(self, node: ast.Call, call: CallInfo) -> Ex:
        stub: Optional[StubFunc] = call.target
        if stub is None:
            return Ex("py::None", NONE)         # object.__init__ does nothing
        base = stub.cls
        name = "__init__" if stub.name == "__init__" else stub.cpp
        owner = next((b for b in (self.cls.mro if self.cls else [])
                      if b.is_stub and base in b.mro), base)
        args = self.operands(self.stub_parts(stub, call, node))
        void = stub.name == "__init__" or self.ty(node) is NONE
        return Ex(f"{owner.cpp}::{name}({', '.join(a.code for a in args)})", self.ty(node),
                  void=void)

    def _call_ctor(self, node: ast.Call, call: CallInfo) -> Ex:
        cls: ClassInfo = call.target
        missing = self.missing_methods(cls)
        if missing:
            return self._abstract_instance(cls, missing, node)
        init = cls.constructor()
        name = self.class_ref(cls)
        if call.args and any(not isinstance(a.param, ParamInfo) for a in call.args):
            parts = [(a.expr, lambda a=a: self.expr(a.expr)) for a in call.args if a.expr]
            for arg in call.args:
                for item in arg.items or []:
                    if isinstance(item, ast.Starred):
                        raise self.error("* arguments are not supported here", node)
                    parts.append((item, lambda i=item: self.own(i)))
        else:
            parts = self.user_parts(init, call.args, node)
        args = self.operands(parts)
        return Ex(f"py::make<{name}>({', '.join(a.code for a in args)})", InstT(cls))

    def _abstract_instance(self, cls: ClassInfo, missing: list[str], node: ast.Call) -> Ex:
        """Creating an abstract class fails when the program gets there."""
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            if not isinstance(arg, (ast.Constant, ast.Name)):
                self.out.line(f"static_cast<void>({self.own(arg).code});")
        return Ex(f"{self._no_instance(cls, missing, '')}()", InstT(cls))

    def _no_instance(self, cls: ClassInfo, missing: list[str], params: str) -> str:
        """The constructor of an abstract class as a C++ function."""
        names = ", ".join(f"'{m}'" for m in missing)
        text = (f"Can't instantiate abstract class {cls.name} without an implementation for "
                f"abstract method{'s' if len(missing) > 1 else ''} {names}")
        return (f"[]({params}) -> {self.types.cpp(InstT(cls))} {{ "
                f"py::throw_error<py::TypeError>({string_literal(text)}); }}")

    def _call_enum_ctor(self, node: ast.Call, call: CallInfo) -> Ex:
        cls: ClassInfo = call.target
        arg = call.args[0].expr if call.args else node.args[0]
        return Ex(f"{self.class_ref(cls)}::py_from_value({self.own(arg).code})", InstT(cls))

    # -- values ------------------------------------------------------------
    def _call_value(self, node: ast.Call, call: CallInfo) -> Ex:
        return self.call_value(None, node, call)

    def call_value(self, callee: Optional[Ex], node: ast.Call, call: CallInfo) -> Ex:
        """Call a py::Func (or an Any) held in a variable."""
        ty = callee.ty if callee is not None else self.ty(node.func)
        if not isinstance(ty, FuncT):
            return self._dynamic_call(callee or self.expr(node.func), node)
        args = [a.expr for a in call.args if a.expr is not None] or list(node.args)
        if any(isinstance(a, ast.Starred) for a in args) or len(args) != len(ty.params):
            boxed = self.types.convert(callee or self.expr(node.func), ANY, explicit=True)
            return self.types.convert(self._dynamic_call(boxed, node), slot(self.ty(node)))
        parts: list[Part] = [(node.func, lambda: callee or self.expr(node.func))]
        parts += [(a, lambda a=a, p=p: self.value(a, p)) for a, p in zip(args, ty.params)]
        target, *done = self.operands(parts)
        code = f"{target.paren(P_PRIMARY)}({', '.join(d.code for d in done)})"
        if type_of(ty.ret) is NONE:
            return Ex(code, NONE, void=True)
        return Ex(code, slot(ty.ret))

    def _call_dynamic(self, node: ast.Call, call: CallInfo) -> Ex:
        if isinstance(call.target, ClassInfo) and self._needs_args(node):
            made = self._construct_by_name(call.target, node)
            if made is not None:
                return made
        target = self.types.convert(self.expr(node.func), ANY, explicit=True)
        return self._dynamic_call(target, node)

    def _construct_by_name(self, cls: ClassInfo, node: ast.Call) -> Optional[Ex]:
        """`Item(**data)`: the arguments are only matched to the parameters at run time,
        and any of them may be given, so every parameter is taken."""
        method = "__new__" if cls.is_namedtuple else "__init__"
        parts = self._whole_constructor(cls, f"{cls.name}.{method}")
        if parts is None:
            return None
        signature, code, meta = parts
        return Ex(f"py::call_bound<{signature}>({{{meta}, .method = true}}, {code}, "
                  f"{self.args_object(node).code})", ANY)

    def _whole_constructor(self, cls: ClassInfo, name: str) -> Optional[tuple[str, str, str]]:
        """Signature, C++ function and py::FuncMeta fields of a constructor that takes
        every parameter and knows its defaults."""
        params = cls.ctor_params()
        missing = self.missing_methods(cls)
        if missing:                                           # abstract: the arguments do not matter
            rest = ("py::VTuple<py::Any>", "py::Dict<py::Str, py::Any>")
            return (f"{self.types.cpp(InstT(cls))}({', '.join(rest)})",
                    self._no_instance(cls, missing, ", ".join(rest)),
                    f'.name = "{name}", .varargs = true, .kwargs = true')
        kinds = [p.kind for p in params]
        if set(kinds) - {"pos", "kwonly"} or kinds != sorted(kinds, reverse=True):
            return None
        types = [self.types.slot(p.info.var) for p in params]
        names = [cpp_ident(p.name) for p in params]
        given = list(names)
        defaults = []
        for i, p in enumerate(params):
            if p.default is None:
                if defaults:
                    defaults.append("py::FuncMeta::required()")
            elif not p.default_factory and isinstance(p.default, ast.Constant):
                defaults.append(self.value(p.default, ANY).code)
            elif p.default_factory and isinstance(p.default, ast.Name) \
                    and p.default.id in ("list", "dict", "set"):
                kind = {"list": "List<py::Any>", "dict": "Dict<py::Any, py::Any>",
                        "set": "Set<py::Any>"}[p.default.id]
                defaults.append(f"py::Any(py::{kind}::make())")
            else:  # worked out only when the argument is missing
                defaults.append("py::FuncMeta::computed()")
                given[i] = f"py::given<{types[i]}>({names[i]}, [] {{ return " \
                           f"{self._late_default(cls, p)}; }})"
                types[i] = "py::Any"
        head = ", ".join(f"{t} {n}" for t, n in zip(types, names))
        meta = f'.name = "{name}"'
        if params:
            meta += f""", .params = {{{', '.join(f'"{p.name}"' for p in params)}}}"""
        meta += f", .defaults = {{{', '.join(defaults)}}}" if defaults else ""
        meta += f", .kwonly = {kinds.count('kwonly')}" if "kwonly" in kinds else ""
        make = f"[]({head}) {{ return py::make<{self.class_ref(cls)}>({', '.join(given)}); }}"
        return f"py::Ref<{self.class_ref(cls)}>({', '.join(types)})", make, meta

    def _late_default(self, cls: ClassInfo, param: ParamInfo) -> str:
        """A constructor default that is not a plain constant."""
        for c in cls.mro:
            if not c.is_stub and "__init__" in c.methods:
                return self.default_value(c.methods["__init__"], param).code
            if not c.is_stub and (c.is_dataclass or c.is_namedtuple):
                break
        if param.static_default:
            return f"{self.class_ref(param.info.owner)}::{param.info.cpp_name}_default"
        if self.needs_factory(param):
            return f"{self.class_ref(param.info.owner)}::{param.info.cpp_name}_factory()"
        with self.capture() as buffer:
            ex = self.value(param.default, slot(param.info.var))
        if buffer.lines or "\n" in ex.code:
            raise self.error(f"the default of '{param.name}' is too complex", param.default,
                             "move it into a function")
        return ex.code.replace("[&]", "[]")

    def _kept_for_arguments(self, target: Ex, source: ast.expr, node: ast.Call) -> Ex:
        """What is called, saved first if the arguments could change it."""
        of = self.gen.effects.of
        values = [*node.args, *(k.value for k in node.keywords)]
        return self.temp(target) if any(of(source).conflicts(of(a)) for a in values) else target

    def _dynamic_call(self, target: Ex, node: ast.Call) -> Ex:
        target = self._kept_for_arguments(target, node.func, node)
        if self._needs_args(node):
            return Ex(f"{target.paren(P_PRIMARY)}.call_args({self.args_object(node).code})", ANY)
        args = self.operands([(a, lambda a=a: self.value(a, ANY)) for a in node.args])
        return Ex(f"{target.paren(P_PRIMARY)}({', '.join(a.code for a in args)})", ANY)

    @staticmethod
    def _needs_args(node: ast.Call) -> bool:
        return bool(node.keywords) or any(isinstance(a, ast.Starred) for a in node.args)

    def args_object(self, node: ast.Call) -> Ex:
        """A py::Args with every positional and keyword argument."""
        stars = any(isinstance(a, ast.Starred) for a in node.args) or any(
            k.arg is None for k in node.keywords)
        if not stars:
            parts = [(a, lambda a=a: self.value(a, ANY)) for a in node.args]
            parts += [(k.value, lambda k=k: self.value(k.value, ANY)) for k in node.keywords]
            done = [d.code for d in self.operands(parts, ordered=True)]
            count = len(node.args)
            named = [f'{{"{k.arg}", {v}}}' for k, v in zip(node.keywords, done[count:])]
            return Ex(f"py::Args{{{{{', '.join(done[:count])}}}, {{{', '.join(named)}}}}}", ANY)
        out = self.names.fresh("args")
        with self.capture() as buffer:
            self.out.line(f"py::Args {out};")
            for arg in node.args:
                if isinstance(arg, ast.Starred):
                    self.out.line(f"for (py::Any item : {self.own(arg.value).code}) "
                                  f"{out}.pos.push_back(item);")
                else:
                    self.out.line(f"{out}.pos.push_back({self.value(arg, ANY).code});")
            for keyword in node.keywords:
                if keyword.arg is None:
                    mapping = self.own(keyword.value)
                    if mapping.ty is ANY:
                        name = self.names.fresh("mapping")
                        self.out.line(f"for (const py::Any {name} = {mapping.code}; "
                                      f"py::Any key : {name}) {out}.kw.emplace_back("
                                      f"py::cast<py::Str>(key), {name}.getitem(key));")
                        continue
                    self.out.line(f"for (auto [key, item] : {mapping.code}.items()) "
                                  f"{out}.kw.emplace_back(py::cast<py::Str>(key), item);")
                else:
                    self.out.line(f'{out}.kw.emplace_back("{keyword.arg}", '
                                  f"{self.value(keyword.value, ANY).code});")
        self._no_yield(node)
        return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ANY)

    def _call_dynamic_method(self, node: ast.Call, call: CallInfo) -> Ex:
        recv = self.types.convert(self.expr(call.recv), ANY, explicit=True)
        of = self.gen.effects.of
        if call.target in self.gen.field_names and any(
                of(a).writes for a in [*node.args, *(k.value for k in node.keywords)]):
            found = self.temp(Ex(f"{recv.paren(P_PRIMARY)}.getattr({string_literal(call.target)})", ANY))
            return self._dynamic_call(found, node)            # maybe a variable: read it first
        recv = self._kept_for_arguments(recv, call.recv, node)
        name = string_literal(call.target)
        if self._needs_args(node):
            return Ex(f"{recv.paren(P_PRIMARY)}.call_method_args({name}, "
                      f"{self.args_object(node).code})", ANY)
        args = self.operands([(a, lambda a=a: self.value(a, ANY)) for a in node.args])
        return Ex(f"{recv.paren(P_PRIMARY)}.call_method({', '.join([name, *(a.code for a in args)])})",
                  ANY)

    # -- runtime functions -------------------------------------------------
    def stub_parts(self, stub: StubFunc, call: CallInfo, node: ast.AST) -> list[Part]:
        """Arguments in C++ order: positional, keyword-only, then *args items."""
        by_kind: dict[str, list[BoundArg]] = {"pos": [], "kwonly": [], "vararg": [], "kwarg": []}
        for arg in call.args:
            by_kind[arg.param.kind if arg.param is not None else "pos"].append(arg)
        items = [i for a in by_kind["vararg"] for i in a.items or []]
        named = [k for a in by_kind["kwarg"] for k in a.kw_items or []]
        fixed = by_kind["pos"] + by_kind["kwonly"]
        keywords = stub.name != "format" and any(p.kind == "kwarg" for p in stub.params)
        while fixed and not items and not keywords and fixed[-1].is_default:
            fixed.pop()
        parts = [self._stub_part(stub, call, arg) for arg in fixed]
        if call.star:
            parts.append(self._star_items(items, node))
        else:
            target = next((a.target for a in by_kind["vararg"]), None)
            ann = next((a.param.ann for a in by_kind["vararg"]), None)
            parts += [(i, lambda i=i: self.stub_value_arg(i, ann, target, stub)) for i in items]
        if keywords:
            parts.insert(len(fixed), self._keyword_dict(named, node))
        elif named:
            raise self.error("keyword arguments are not supported here", node)
        return parts

    def _keyword_dict(self, named: list, node: ast.AST) -> Part:
        """**kwargs of a runtime function: one dict in front of the *args items."""
        name = "py::Dict<py::Str, py::Any>"
        if any(key is None for key, _ in named):
            return node, lambda: self._spread_keywords(named, name, node)

        def build() -> Ex:
            done = self.operands([(v, lambda v=v: self.value(v, ANY)) for _, v in named])
            pairs = ", ".join(f'{{"{k}", {v.code}}}' for (k, _), v in zip(named, done))
            return Ex(f"{name}{{{pairs}}}" if pairs else f"{name}::make()", ANY)
        return node if named else None, build

    def _spread_keywords(self, named: list, name: str, node: ast.AST) -> Ex:
        out = self.names.fresh("named")
        with self.capture() as buffer:
            self.out.line(f"auto {out} = {name}::make();")
            for key, value in named:
                if key is None:
                    self.out.line(f"py::add_keywords({out}, {self.own(value).code});")
                else:
                    self.out.line(f'{out}.set("{key}", {self.value(value, ANY).code});')
        self._no_yield(node)
        return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ANY)

    def _star_items(self, items: list[ast.expr], node: ast.AST) -> Part:
        if len(items) == 1 and isinstance(items[0], ast.Starred):
            return items[0].value, lambda: self.own(items[0].value)
        first = next(i for i in items if isinstance(i, ast.Starred))
        ty = Con(self._list_class(node), (getattr(first, "elem_ty", None) or _any_var(),))
        return node, lambda: self._starred_display(items, ty)

    def _stub_part(self, stub: StubFunc, call: CallInfo, arg: BoundArg) -> Part:
        param: StubParam = arg.param
        if arg.is_default:
            return None, lambda: self._stub_default(param, call)
        return arg.expr, lambda: self.stub_value_arg(arg.expr, param.ann if param else None,
                                                     arg.target, stub)

    def _stub_default(self, param: StubParam, call: CallInfo) -> Ex:
        default = param.default
        if isinstance(default, ast.Tuple) and not default.elts:
            names = [n.id for n in ast.walk(param.ann) if isinstance(n, ast.Name)
                     and n.id in call.type_args] if param.ann is not None else []
            elem = self.types.slot(call.type_args[names[0]]) if names else ""
            return Ex(f"py::List<{elem}>::make()" if elem else "py::VTuple<py::Any>::make()", ANY)
        if isinstance(default, ast.Constant):
            from .literals import constant
            if default.value == b"":
                return Ex("py::bytes_()", ANY)
            ex = constant(default.value)
            if ex is not None:
                return ex
        if isinstance(default, ast.UnaryOp) and isinstance(default.operand, ast.Constant):
            return Ex(f"-{default.operand.value}", INT, raw=True)
        raise self.error(f"internal: cannot write the default of '{param.name}'", default)

    def stub_value_arg(self, node: ast.expr, ann: Optional[ast.expr], target,
                       stub: StubFunc) -> Ex:
        """One argument of a runtime function, converted as its annotation says."""
        if isinstance(node, ast.GeneratorExp) and stub.name in _EAGER | {"__init__"}:
            return self.eager_generator(node)
        name = ann_name(ann)
        wanted = type_of(target) if target is not None else None
        if name == "Callable" or isinstance(wanted, FuncT):
            ex = self.expr(node, wanted)
            if not self._takes_callable(ann) and ex.raw and isinstance(ex.ty, FuncT):
                made = self.types.convert(ex, ex.ty, explicit=True)     # {Cat: 1}.get(Cat), listeners.index(f)
                if isinstance(wanted, FuncT) and len(wanted.params) != len(ex.ty.params):
                    made = Ex(f"py::cast<{self.types.cpp(wanted)}>({made.code})", wanted)
                return made
            if isinstance(ex.ty, FuncT):
                shown = ex.raw and stub.cls is not None and stub.cls.name == "defaultdict"
                return self._factory(ex) if shown else self._with_defaults(ex, wanted)
            return ex if isinstance(ex.ty, ClassT) else self._callable_from(ex, wanted)
        if name in _PRIM_ANN:
            return self.value(node, _PRIM_ANN[name])
        if name in ("Iterable", "Mapping", "Iterator") or isinstance(ann, ast.BinOp):
            ex = self._deduced(self.own(node))
            kind = ex.ty.cls.value_kind if isinstance(ex.ty, InstT) and not ex.ty.cls.is_stub else None
            if kind and any(isinstance(n, ast.Name) and n.id == kind for n in ast.walk(ann)):
                return self.types.convert(ex, _PRIM_ANN[kind])          # `int | None`: an IntEnum member
            if ex.ty is ANY and ann is not None and ast.unparse(ann) == "str | None":
                return self.types.convert(ex, STR)            # a null str is None
            return ex
        if wanted is None:
            ex = self.own(node)
            cls = self._handle_class(ann, stub) if ex.ty is ANY else None
            return Ex(self._from_any(ex.code, ann, stub), Con(cls)) if cls is not None else ex
        ex = self.expr(node, wanted)
        if ex.void or not self.types.same(ex.ty, wanted):
            return self.types.convert(ex, wanted, explicit=not ex.raw)
        return ex

    def _from_any(self, code: str, ann: Optional[ast.expr], stub: StubFunc) -> str:
        """A py::Any as the parameter type of a runtime function."""
        kind = _PRIM_ANN.get(ann_name(ann))
        cls = self._handle_class(ann, stub)
        if cls is not None:
            return f"py::cast<py::Ref<{cls.cpp}>>({code})"
        return self.types.convert(Ex(code, ANY), kind).code if kind not in (None, ANY) else code

    @staticmethod
    def _handle_class(ann: Optional[ast.expr], stub: StubFunc) -> Optional[StubClass]:
        """The class a parameter of a runtime function names, if its objects are py::Ref."""
        found = stub.module.scope.get(ann.id) if isinstance(ann, ast.Name) else None   # type: ignore
        plain = isinstance(found, StubClass) and found.is_ref and not found.type_params
        return found if plain and not found.is_object and not found.is_exception else None

    @staticmethod
    def _takes_callable(ann: Optional[ast.expr]) -> bool:
        return ann is not None and any(isinstance(n, ast.Name) and n.id == "Callable"
                                       for n in ast.walk(ann))

    def _factory(self, ex: Ex) -> Ex:
        """What defaultdict() calls, in a form that print() can name: `<class 'int'>`, `<function f at ...>`."""
        made = type_of(ex.ty.ret)
        if ".type = " not in (ex.meta or ""):
            return ex if "<lambda>" in (ex.meta or "<lambda>") else self.types.convert(ex, ANY, explicit=False)
        if '.module = "' in ex.meta and (made in (INT, FLOAT, BOOL, STR) or (
                isinstance(made, Con) and made.cls.name in ("list", "dict", "set", "deque", "Counter", "OrderedDict"))):
            return Ex(f"py::Factory<{self.types.cpp(made)}>{{}}", ex.ty, raw=True)
        return self.types.convert(ex, ANY, explicit=False)

    def _with_defaults(self, ex: Ex, wanted: Optional[Type]) -> Ex:
        """A bare C++ function loses its default arguments: wrap it when they are needed."""
        if not ex.raw or ".defaults" not in (ex.meta or "").split(".whole")[0] or '.params = {""}' in ex.meta:
            return ex                                         # nobody here calls str() without one
        if not isinstance(wanted, FuncT):
            return self.types.convert(ex, ANY, explicit=True)
        count = len(wanted.params)
        if count >= len(ex.ty.params):
            return ex
        names = [f"x{i + 1}" for i in range(count)]
        head = ", ".join(f"{self.types.slot(p)} {n}" for p, n in zip(wanted.params, names))
        boxed = self.types.convert(ex, ANY, explicit=True)
        result = self.types.convert(Ex(f"f({', '.join(names)})", ANY), wanted.ret)
        back = "" if type_of(wanted.ret) is NONE else "return "
        return Ex(f"[f = {boxed.code}]({head}) {{ {back}{result.code}; }}", wanted, raw=True)

    def _callable_from(self, ex: Ex, wanted: Optional[Type]) -> Ex:
        """An object, Any or None where the runtime expects something it can call."""
        cls = self.user_class(ex.ty)
        method = cls.find_method("__call__") if cls is not None else None
        if method is not None:
            params = [(self.types.slot(p.info.var), p.info.cpp_name) for p in method.params]
            back = "" if self.return_type(method) == "void" else "return "
            return Ex(f"[call = {ex.code}]({', '.join(f'{t} {n}' for t, n in params)}) {{ {back}"
                      f"call->{method.cpp_name}({', '.join(n for _, n in params)}); }}",
                      self._func_type(method), raw=True)
        if ex.ty is NONE or wanted is None or ex.ty is ANY:
            return ex
        return self.types.convert(ex, wanted)

    def _deduced(self, ex: Ex) -> Ex:
        return self.types.convert(ex, ex.ty, explicit=True) if ex.raw and ex.ty is STR else ex

    def stub_name(self, stub: StubFunc, call: CallInfo) -> str:
        """The C++ name with ``{T}`` filled in and the ``_star`` suffix applied."""
        name = stub.cpp
        if call.star:
            head, angle, rest = name.partition("<")
            name = f"{head.rstrip('_')}_star{angle}{rest}"
        for var, ty in call.type_args.items():
            name = name.replace(f"{{{var}}}", self.types.slot(ty))
        return name

    def stub_result(self, code: str, node: ast.Call) -> Ex:
        ty = self.ty(node)
        target = getattr(node.call, "target", None)           # partial() makes a C++ lambda
        raw = getattr(target, "name", "") == "partial" and isinstance(ty, FuncT)
        return Ex(code, ty, void=ty is NONE, raw=raw)

    def _call_stub_func(self, node: ast.Call, call: CallInfo) -> Ex:
        stub: StubFunc = call.target
        quick = self._generator_shortcut(node, stub)
        if quick is not None:
            return quick
        args = self.operands(self.stub_parts(stub, call, node), inside=self.gen.effects.inside(node))
        return self.stub_result(
            f"{self.stub_name(stub, call)}({', '.join(a.code for a in args)})", node)

    def _generator_shortcut(self, node: ast.Call, stub: StubFunc) -> Optional[Ex]:
        """any(...), all(...) and sum(...) over a generator expression."""
        if len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.GeneratorExp) \
                or not stub.cpp.startswith("py::") or stub.cpp.count("::") != 1:
            return None
        if stub.name in ("any", "all"):
            return self.quantifier(node.args[0], stub.name == "any")
        if stub.name == "sum" and self.ty(node) is INT:
            return self.integer_sum(node.args[0])
        return None

    def _call_stub_method(self, node: ast.Call, call: CallInfo) -> Ex:
        stub: StubFunc = call.target
        if stub.name == "__init__" and stub.cls.is_object:
            return Ex("py::None", NONE)         # object.__init__(self) does nothing
        if stub.name == "format" and node.keywords and self.ty(call.recv) is STR:
            return self._format_with_names(node, call)
        parts = self.stub_parts(stub, call, node)
        if stub.is_static:
            args = ", ".join(a.code for a in self.operands(parts))
            home = stub.cls if stub.cls is not None and stub.cls.is_ref else None
            owner = "" if "::" in stub.cpp else \
                (home.cpp if home is not None else self.types.cpp(self.ty(node))) + "::"
            return self.stub_result(f"{owner}{self.stub_name(stub, call)}({args})", node)
        if "::" in stub.cpp:
            recv = (call.recv, lambda: self.own(call.recv))
            args = ", ".join(a.code for a in self.operands([recv, *parts]))
            return self.stub_result(f"{self.stub_name(stub, call)}({args})", node)
        base = self.ty(call.recv)
        enum_kind = base.cls.value_kind if isinstance(base, InstT) and not base.cls.is_stub else None
        if stub.cls is not None and (base is ANY or enum_kind == stub.cls.name):   # set.union(x, y)
            base = self.boxed_type(stub.cls, node)
            subject = self.temp(self.types.convert(self.expr(call.recv), base, explicit=True))
            args = ", ".join(a.code for a in self.operands(parts))
            arrow = "->" if self._is_ref(base) else "."
            return self.stub_result(f"{subject.code}{arrow}{self.stub_name(stub, call)}({args})", node)
        arrow = "->" if self._is_ref(base) else "."
        name = self.stub_name(stub, call)
        named = getattr(getattr(node.func, "value", None), "sym", None)
        if isinstance(named, StubClass) and named.is_ref and isinstance(base, InstT):
            name = f"{named.cpp}::{name}"       # Exception.__init__(self, ...): not our own

        def target() -> Ex:
            if self.is_self(call.recv):
                return Ex("this->" if self._hidden(name) else "", ANY)
            return Ex(self.receiver(call.recv) + arrow, ANY)

        effects = self.gen.effects.of(call.recv)
        moved = any(effects.conflicts(self.gen.effects.of(n)) for n, _ in parts if n is not None) \
            or effects.reads and any(self.gen.effects.runs_user_code(n) for n, _ in parts if n is not None)
        if moved and not self.is_self(call.recv):
            recv = Ex(self.temp(self.own(call.recv)).code + arrow, ANY)
        else:
            recv = target()
        args = self.operands(parts)
        code = f"{recv.code}{name}({', '.join(a.code for a in args)})"
        if stub.name in ("get", "pop") and len(args) == 2 and self.types.cpp(args[1].ty) == "py::Any":
            result = self.types.cpp(self.ty(node))
            if result != "py::Any":                     # the default is a variable that only ever holds None
                code = f"py::cast<{result}>({code})"
        return self.stub_result(code, node)

    def _format_with_names(self, node: ast.Call, call: CallInfo) -> Ex:
        """"{x}".format(x=1): the names travel in a dict."""
        if any(isinstance(a, ast.Starred) for a in node.args) or len(node.keywords) > 1 \
                and any(k.arg is None for k in node.keywords):
            raise self.error("this combination of arguments is not supported for format()", node)
        recv = (call.recv, lambda: self.types.convert(self.expr(call.recv), STR, explicit=True))
        parts = [recv, *((a, lambda a=a: self.own(a)) for a in node.args)]
        parts += [(k.value, lambda k=k: self.value(k.value, ANY) if k.arg else self.own(k.value))
                  for k in node.keywords]
        done = [d.code for d in self.operands(parts)]
        count = 1 + len(node.args)
        names = done[count]
        if node.keywords[0].arg is not None:
            pairs = [f'{{"{k.arg}", {v}}}' for k, v in zip(node.keywords, done[count:])]
            names = f"py::Dict<py::Str, py::Any>{{{', '.join(pairs)}}}"
        return Ex(f"{done[0]}.format_kw({', '.join([names, *done[1:count]])})", STR)

    def _call_stub_ctor(self, node: ast.Call, call: CallInfo) -> Ex:
        cls: StubClass = call.target
        stub = call.stub
        ty = self.ty(node)
        if cls.is_object:                                     # Object itself is abstract
            return Ex("py::object()", ty)
        if len(node.args) == 1 and isinstance(node.args[0], ast.GeneratorExp) \
                and cls.name in ("list", "set") and isinstance(ty, Con) and ty.cls is cls:
            return self.eager_generator(node.args[0], ty)
        args = self.operands(self.stub_parts(stub, call, node)) if stub is not None else []
        code = ", ".join(a.code for a in args)
        if stub is not None and "::" in stub.cpp:
            return Ex(f"{self.stub_name(stub, call)}({code})", ty)
        name = self.types.cpp(ty)
        if cls.name == "OSError" and len(args) > 1:
            return Ex(f"py::make_os_error({code})", ty)
        if cls.is_ref:
            return Ex(f"py::make<{name.removeprefix('py::Ref<').removesuffix('>')}>({code})", ty)
        return Ex(f"{name}::make({code})", ty)

    # -- callables as values -----------------------------------------------
    def func_value(self, func: FuncInfo, node: ast.AST) -> Ex:
        return self.callable(func, self.func_name(func))

    def callable(self, func: FuncInfo, code: str) -> Ex:
        """``code``, a C++ function or lambda for ``func``, ready to become a py::Func."""
        order = self.meta_order(func)
        odd = [p for p in func.params if p.kind == "kwarg"
               and slot(slot(p.info.var).args[0]) is not STR]
        if order != func.params or odd or func.is_contextmanager:   # the runtime wants *args, **kwargs last
            params, args = [], {}
            for p in order:
                name, ty = p.info.cpp_name, self.types.slot(p.info.var)
                args[p.name] = f"{ty}::make({name})" if p in odd else name
                if p in odd:
                    ty = f"py::Dict<py::Str, {self.types.slot(slot(p.info.var).args[1])}>"
                params.append(f"{ty} {name}")
            plain = re.fullmatch(r"[\w:]+", code) is not None and func.parent is None
            back = "" if self.return_type(func) == "void" else "return "
            same = f", .same = reinterpret_cast<const void*>(&{code})" if plain else \
                f", .same = {code}.identity()" if self.needs_identity(func) and code == func.cpp_name else ""
            result = self.as_value(func, f"{code if plain else 'f'}({', '.join(args[p.name] for p in func.params)})")
            code = f"[{'' if plain else 'f = ' + code}]({', '.join(params)}) {{ {back}{result}; }}"
            return Ex(code, self._func_type(func), raw=True, meta=self.func_meta(func)[:-1] + same + "}")
        return Ex(code, self._func_type(func), raw=True, meta=self.func_meta(func))

    @staticmethod
    def meta_order(func: FuncInfo) -> list[ParamInfo]:
        """Parameters in the order dynamic calls pass them."""
        rank = {"pos": 0, "kwonly": 1, "vararg": 2, "kwarg": 3}
        return sorted(func.params, key=lambda p: rank[p.kind])

    def _func_type(self, func: FuncInfo) -> FuncT:
        params = []
        for param in self.meta_order(func):
            var = param.info.var
            if param.kind == "kwarg" and slot(slot(var).args[0]) is not STR:
                var = Var(Con(slot(var).cls, (Var(STR), slot(var).args[1])))
            params.append(var)
        return FuncT(tuple(params), Var(ANY) if func.is_contextmanager else func.ret)

    @staticmethod
    def as_value(func: FuncInfo, call: str) -> str:
        """The result of ``call`` where the called function was a value."""
        return f"py::context_manager({call})" if func.is_contextmanager else call

    def _meta_name(self, func: FuncInfo) -> str:
        if func.wraps is None or not self.gen.function_names:
            return f'"{func.qualname if func.kind != "lambda" else "<lambda>"}"'
        wrapped = getattr(func.wraps, "sym", None)          # @functools.wraps(wrapped)
        if isinstance(wrapped, FuncInfo):                     # it may have taken another's name too
            return self._meta_name(wrapped)
        ex = self.own(func.wraps)
        name = f"{ex.code}.qualname()" if isinstance(ex.ty, FuncT) else \
            f'py::str({self.types.convert(ex, ANY, explicit=True).code}.getattr("__qualname__"))'
        return f"{self.support('intern')}({name})"

    def func_meta(self, func: FuncInfo) -> str:
        """The py::FuncMeta that lets dynamic callers bind keywords and defaults."""
        named = [p for p in func.params if p.kind in ("pos", "kwonly")]
        parts = [f".name = {self._meta_name(func)}"]
        if named:
            parts.append(".params = {" + ", ".join(f'"{p.name}"' for p in named) + "}")
        first = next((i for i, p in enumerate(named) if p.default is not None), len(named))
        if first < len(named):
            values = [self.default_value(func, p).code if p.default is not None
                      else "py::FuncMeta::required()" for p in named[first:]]
            parts.append(f".defaults = {{{', '.join(values)}}}")
        kinds = [p.kind for p in func.params]
        if "vararg" in kinds:
            parts.append(".varargs = true")
        if "kwarg" in kinds:
            parts.append(".kwargs = true")
        if "kwonly" in kinds:
            parts.append(f".kwonly = {kinds.count('kwonly')}")
        return "{" + ", ".join(parts) + "}"

    def class_value(self, cls, node: ast.expr, want: Optional[Type]) -> Ex:
        """A class used as a function that makes instances."""
        if cls.is_exception and not isinstance(want, FuncT) and not isinstance(self.ty(node), FuncT) \
                and self._takes_anything(cls):
            name = cls.cpp if cls.is_stub else self.class_ref(cls)
            many = FuncT((Var(Con(self.gen.registry.cls("tuple"), (Var(ANY),))),), Var(ANY))
            return Ex(f"[](py::VTuple<py::Any> xs) {{ return py::make_star<{name}>(xs); }}", many,
                      raw=True, meta=f'{{.name = "{getattr(cls, "qualname", cls.name)}", .varargs = true'
                                     f"{self._class_tag(cls, node)}}}")
        if isinstance(cls, StubClass):
            return self._stub_class_value(cls, node, want)
        ty = self.ty(node)
        if not isinstance(ty, FuncT):
            ty = cls.as_func_type()
        if ty is not None and isinstance(want, FuncT) and ty.least <= len(want.params) < len(ty.params):
            ty = FuncT(ty.params[:len(want.params)], ty.ret, least=ty.least)
        boxed = ""
        named = cls.ctor_params()
        least = cls.ctor_arity()[0]
        optional = ty is not None and (least < len(named) or len(ty.params) < len(named))
        if not cls.is_enum and (ty is None or optional):
            parts = self._whole_constructor(cls, cls.name)
            if parts is not None:
                boxed = f"py::func<{parts[0]}>({parts[1]}, " \
                        f"{{{parts[2]}{self._class_tag(cls, node)}}})"
                if ty is None:
                    return Ex(boxed, ANY)
        if ty is None:
            raise self.error(f"class '{cls.name}' cannot be used as a value: its constructor "
                             "does not take plain positional parameters", node,
                             "wrap it in a lambda")
        params = [(f"{self.types.slot(p)}", cpp_ident(info.name))
                  for p, info in zip(ty.params, named)]
        head = ", ".join(f"{t} {n}" for t, n in params)
        code = f"[]({head}) {{ return py::make<{self.class_ref(cls)}>(" \
               f"{', '.join(n for _, n in params)}); }}"
        if len(params) < least:                               # kept with classes that take fewer
            text = string_literal(self._missing(cls, [i.name for i in named[len(params):least]]))
            code = f"[]({', '.join(t for t, _ in params)}) -> {self.types.ret(ty.ret)} " \
                   f"{{ py::raise(py::make<py::TypeError>({text})); }}"
        missing = self.missing_methods(cls)
        if missing:
            code = self._no_instance(cls, missing, ", ".join(t for t, _ in params))
        names = ", ".join(f'"{info.name}"' for info in cls.ctor_params())
        meta = f'{{.name = "{cls.qualname}"' + (f", .params = {{{names}}}" if names else "")
        meta += self._class_tag(cls, node)
        if boxed:
            meta += f", .whole = {boxed}"
        return Ex(code, ty, raw=True, meta=meta + "}", boxed=boxed)

    @staticmethod
    def _missing(cls: ClassInfo, names: list[str]) -> str:
        """CPython's message for a constructor called without these arguments."""
        method = "__new__" if cls.is_namedtuple else "__init__"
        *others, last = [repr(n) for n in names]
        listed = last if not others else f"{others[0]} and {last}" if len(others) == 1 \
            else f"{', '.join(others)}, and {last}"
        return f"{cls.qualname}.{method}() missing {len(names)} required positional " \
               f"argument{'s' if others else ''}: {listed}"

    def _takes_anything(self, cls) -> bool:
        """Is the constructor of this exception class BaseException's?"""
        for c in cls.mro:
            if not c.is_stub and ("__init__" in c.methods or self._generated_init(c)):
                return False
            if c.is_stub and "__init__" in c.methods:
                return c.name == "BaseException"
        return False

    def _class_tag(self, cls, node: ast.expr) -> str:
        """The part of a py::FuncMeta that makes a function a class."""
        module = cls.module if cls.is_stub else \
            "__main__" if cls.module.is_main else cls.module.name
        return f", .type = &py::class_tag<{self._boxed_name(cls, node)}>" + (
            "" if module == "__main__" else f', .module = "{module}"')

    def _stub_class_value(self, cls: StubClass, node: ast.expr, want: Optional[Type]) -> Ex:
        converters = {"int": "py::int_", "float": "py::float_", "bool": "py::bool_",
                      "str": "py::str", "bytes": "py::bytes_", "bytearray": "py::bytearray_",
                      "memoryview": "py::memoryview_", "range": "py::range"}
        ty = want if isinstance(want, FuncT) else self.ty(node)
        result = type_of(ty.ret) if isinstance(ty, FuncT) else None
        count = len(ty.params) if isinstance(ty, FuncT) else 1
        if cls.name in converters:
            make = converters[cls.name]
        elif isinstance(result, Con) and not result.cls.is_ref:
            make = f"{self.types.cpp(result)}::make"
        elif cls.is_ref and not cls.type_params and not cls.is_object:
            make = f"py::make<{cls.cpp}>"
        elif cls.name in ("list", "tuple", "dict", "set", "frozenset"):
            make = f"{self._boxed_name(cls, node)}::make"
        else:
            raise self.error(f"'{cls.name}' cannot be used as a value here", node,
                             "wrap it in a lambda")
        if not isinstance(ty, FuncT) and want is None:
            ty = FuncT((Var(ANY),), Var(ANY))
        if count == 0:
            return Ex(f"[] {{ return {make}(); }}", ty, raw=True,
                      meta=f'{{.name = "{cls.name}"{self._class_tag(cls, node)}}}')
        if isinstance(ty, FuncT):
            names = [f"x{i + 1}" if count > 1 else "x" for i in range(count)]
            head = ", ".join(f"{self.types.slot(p)} {n}" for p, n in zip(ty.params, names))
            init = cls.methods.get("__init__") or []
            if make.startswith("py::make") and len(init) == 1:            # date takes ints, not Any
                kinds = [_PRIM_ANN.get(ann_name(p.ann)) for p in init[0].params if p.kind == "pos"]
                names = [self.types.convert(Ex(n, slot(p)), kind or slot(p)).code
                         for n, p, kind in zip(names, ty.params, [*kinds, *[None] * count])]
            if cls.name == "range":
                names = [f"py::to_index({n})" if slot(p) is ANY else self.types.convert(Ex(n, slot(p)), INT).code
                         for n, p in zip(names, ty.params)]
            empty = _EMPTY.get(cls.name) if count == 1 and type_of(ty.params[0]) is ANY else None
            alone = f', .params = {{""}}, .defaults = {{{empty}}}' if empty else ""         # int()
            return Ex(f"[]({head}) {{ return {make}({', '.join(names)}); }}", ty, raw=True,
                      meta=f'{{.name = "{cls.name}"{alone}{self._class_tag(cls, node)}}}')
        return Ex(f"[](const auto& x) {{ return {make}(x); }}", ty, raw=True)

    def stub_value(self, stubs: list[StubFunc], node: ast.expr, want: Optional[Type]) -> Ex:
        """A runtime function used as a value."""
        ty = want if isinstance(want, FuncT) else self.ty(node)
        name = stubs[0].cpp
        if "{" in name:
            raise self.error(f"'{stubs[0].name}' cannot be used as a value", node,
                             "wrap it in a lambda")
        whole = f", .whole = {name}_function()" if name in ("py::max", "py::min") else ""
        mark = f'{whole}, .same = &py::function_mark<"{name}">}}'
        meta = f'{{.name = "{stubs[0].shown}"}}'
        many = FuncT((Var(Con(self.gen.registry.cls("tuple"), (Var(ANY),))),), Var(ANY))
        if not isinstance(want, FuncT) and len(stubs) == 1 and stubs[0].params \
                and stubs[0].params[0].kind == "vararg":
            back = "" if isinstance(ty, FuncT) and type_of(ty.ret) is NONE else "return "
            return Ex(f"[](py::VTuple<py::Any> xs) {{ {back}{name}_star(xs); }}",
                      FuncT(many.params, ty.ret if isinstance(ty, FuncT) else Var(ANY)), raw=True,
                      meta=meta[:-1] + ", .varargs = true" + mark)
        own = self.ty(node)
        if isinstance(own, FuncT) and len(own.params) > 1 and not isinstance(want, FuncT):
            pass                            # inference knows how it is called
        elif name in ("py::max", "py::min") and not isinstance(want, FuncT):
            return Ex(f"[](py::VTuple<py::Any> xs) {{ return py::Any(py::len(xs) == 1 ? "
                      f"{name}(xs[0]) : {name}_star(xs)); }}", many, raw=True,
                      meta=meta[:-1] + ", .varargs = true" + mark)
        elif stubs[0].shown in ("zip", "product") and ty is ANY:
            made = "py::zip_star(xs)" if stubs[0].shown == "zip" else "py::itertools::product_repeat_star<py::Any>(1, xs)"
            return Ex(f"[](py::VTuple<py::Any> xs) {{ return py::Any({made}); }}", many, raw=True,
                      meta=meta[:-1] + ", .varargs = true" + mark)
        if isinstance(ty, FuncT):
            names = ["x"] if len(ty.params) == 1 else [f"x{i + 1}" for i in range(len(ty.params))]
            head = ", ".join(f"{self.types.slot(p)} {n}" for p, n in zip(ty.params, names))
            if stubs[0].module.name.startswith("numpy" if len(stubs) > 1 else ("pygame", "numpy")):
                taken = [p for p in stubs[0].params if p.kind == "pos"]
                names = [self._from_any(n, param.ann, stubs[0]) if slot(p) is ANY else n
                         for n, p, param in zip(names, ty.params, taken)] + names[len(taken):]
            elif len(stubs) == 1:                             # date.fromisoformat takes a str, time.sleep a double
                kinds = [_PRIM_ANN.get(ann_name(p.ann)) for p in stubs[0].params if p.kind == "pos"]
                taken = (STR, INT, FLOAT) if stubs[0].is_static else (FLOAT,)
                names = [self.types.convert(Ex(n, slot(p)), kind).code
                         if kind in taken and slot(p) in (ANY, INT, BOOL) and slot(p) is not kind else n
                         for n, p, kind in zip(names, ty.params, [*kinds, *[None] * len(names)])]
            body = f"{name}({', '.join(names)})"
            back = "" if type_of(ty.ret) is NONE else "return "
            if len(stubs) == 1:
                meta = self._stub_meta(stubs[0], len(ty.params))
            if stubs[0].module.name.startswith("numpy"):
                whole = self._whole_function(stubs)
                mark = (f", .whole = {whole}" if whole else "") + mark
            return Ex(f"[]({head}) {{ {back}{body}; }}", ty, raw=True, meta=meta[:-1] + mark)
        return Ex(f"[](const auto&... x) {{ return {name}(x...); }}", ty, raw=True, meta=meta[:-1] + mark)

    def _whole_function(self, stubs: list[StubFunc]) -> str:
        """A py::Func of numpy's function with all its arguments, for calls such as
        `f(a, axis=0)` where f is a variable.  Which overload is meant is found out at run time."""
        if any(not s.params or s.params[0].name != stubs[0].params[0].name
               or {p.kind for p in s.params} - {"pos", "kwonly"} for s in stubs):
            return ""
        known = {p.name: p for s in sorted(stubs, key=lambda s: -len(s.params)) for p in s.params}
        params = sorted(known.values(), key=lambda p: p.kind != "pos")
        needed = {n for n in known if all(any(p.name == n and p.default is None for p in s.params) for s in stubs)}
        if len(needed) == len(params):
            return ""                                         # np.sin: nothing to leave out
        arms: list[tuple[list[str], str]] = []
        for stub in stubs:
            own = {p.name: p for p in stub.params}
            tests = [f"py::left_out({cpp_ident(n)})" for n in known if n not in own]
            if len(stubs) > 1:
                for p in stub.params:
                    name = cpp_ident(p.name)
                    if p.default is None and p.name not in needed:
                        tests.append(f"!py::left_out({name})")
                    if isinstance(p.ann, ast.Constant) and p.ann.value is None:
                        tests.append(f"(py::left_out({name}) || {name}.is_none())")
            # np.arange(5, dtype=int): in C++ an end that is left out is a type of its own
            unset = [p.name for p in stub.params if isinstance(p.default, ast.Constant) and p.default.value is None
                     and isinstance(p.ann, ast.Name) and p.ann.id in stub.type_vars]
            for missing in ([True], [False]) if unset else ([],):
                extra = [f"{'' if missing[0] else '!'}py::left_out({cpp_ident(unset[0])})"] if missing else []
                values = [self._whole_argument(stub, p, bool(missing) and missing[0] and p.name == unset[0])
                          for p in sorted(stub.params, key=lambda p: p.kind != "pos")]
                call = f"{stub.cpp}({', '.join(values)})"
                nothing = isinstance(stub.ret, ast.Constant) and stub.ret.value is None
                arms.append((tests + extra, f"{call}; return py::Any();" if nothing else f"return py::Any({call});"))
        body = " ".join(f"if ({' && '.join(tests)}) {{ {code} }}" if tests else code for tests, code in arms)
        if arms[-1][0]:
            body += f' py::throw_type_error("PyToCPP: {stubs[0].shown}() with these arguments is not supported");'
        head = ", ".join(f"py::Any {cpp_ident(p.name)}" for p in params)
        defaults = ["py::FuncMeta::required()" if p.name in needed else "py::FuncMeta::computed()" for p in params]
        while defaults and defaults[0].endswith("required()"):
            defaults.pop(0)
        meta = f'.name = "{stubs[0].shown}", .params = {{{", ".join(f"{chr(34)}{p.name}{chr(34)}" for p in params)}}}, ' \
               f".defaults = {{{', '.join(defaults)}}}"
        kwonly = sum(p.kind == "kwonly" for p in params)
        meta += f", .kwonly = {kwonly}" if kwonly else ""
        kinds = ", ".join("py::Any" for _ in params)
        return f"py::func<py::Any({kinds})>([]({head}) -> py::Any {{ {body} }}, {{{meta}}})"

    def _whole_argument(self, stub: StubFunc, param: StubParam, unset: bool) -> str:
        name = cpp_ident(param.name)
        if unset:
            return "py::None"
        if isinstance(param.ann, ast.Constant):
            return "py::None"
        kind = _PRIM_ANN.get(ann_name(param.ann))
        cls = self._handle_class(param.ann, stub)
        ty = f"py::Ref<{cls.cpp}>" if cls is not None else \
            self.types.slot(Var(kind)) if kind is not None else "py::Any"
        if param.default is None:
            return f"py::cast<{ty}>({name})" if ty != "py::Any" else name
        default = self._stub_default(param, CallInfo("stub_func", stub)).code
        return f"py::given<{ty}>({name}, [] {{ return {default}; }})"

    def _stub_meta(self, stub: StubFunc, count: int) -> str:
        """The names and defaults of the first parameters, for dynamic callers."""
        params = [p for p in stub.params if p.kind == "pos"][:count]
        meta = f'{{.name = "{stub.shown}"'
        if len(params) < count or not params or any(c in params[-1].name for c in "_0123456789"):
            return meta + "}"
        meta += f", .params = {{{', '.join(f'"{p.name}"' for p in params)}}}"
        given = [p for p in params if isinstance(p.default, ast.Constant)]
        if given and given == params[-len(given):]:
            defaults = [self._stub_default(p, CallInfo("stub_func", stub)).code for p in given]
            meta += f", .defaults = {{{', '.join(f'py::Any({d})' for d in defaults)}}}"
        return meta + "}"

    def _attr_method(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        """A bound method as a value (or Class.method, unbound)."""
        func: FuncInfo = node.sym
        ty = self._func_type(func)
        if func.kind in ("staticmethod", "classmethod"):
            return self.callable(func, self.func_name(func))
        params = [(self.types.slot(p.info.var), p.info.cpp_name) for p in self.meta_order(func)]
        recv = self.names.fresh("self" if self.is_self(node.value) else "obj")
        if isinstance(getattr(node.value, "sym", None), ClassInfo):
            return self._unbound_method(node, func, recv)
        call = self.as_value(func, f"{recv}->{func.cpp_name}({', '.join(p.info.cpp_name for p in func.params)})")
        back = "" if func.ret.type is NONE else "return "
        meta = self.func_meta(func)[:-1] + ", .method = true}"
        head = ", ".join(f"{t} {n}" for t, n in params)
        return self._bound(recv, self.own(node.value).code, head, back + call, ty, meta)

    def _bound(self, recv: str, obj: str, head: str, body: str, ty: Type, meta: str) -> Ex:
        """A method of the object ``obj``, which ``body`` calls ``recv``."""
        bound = ""
        if isinstance(ty, FuncT):
            first = f"const auto& {recv}{', ' if head else ''}"
            bound = f"py::bound<{self.types.signature(ty)}>({obj}, []({first}{head}) {{ {body}; }}, {meta})"
        return Ex(f"[{recv} = {obj}]({head}) {{ {body}; }}", ty, raw=True, meta=meta, bound=bound)

    def _unbound_method(self, node: ast.Attribute, func: FuncInfo, recv: str) -> Ex:
        """Class.method: a function that takes the object first."""
        cls: ClassInfo = node.value.sym
        whole = self.ty(node)
        taken = slot(whole.params[0]) if isinstance(whole, FuncT) and whole.params else InstT(cls)
        obj = recv                               # one decorator for several classes: any object
        if not self.types.same(taken, InstT(cls)):
            obj = self.types.convert(Ex(recv, taken), InstT(cls)).code
        params, args = [f"{self.types.cpp(taken)} {recv}"], {}
        for p in self.meta_order(func):
            name, ty = p.info.cpp_name, self.types.slot(p.info.var)
            args[p.name] = name
            if p.kind == "kwarg" and slot(slot(p.info.var).args[0]) is not STR:
                args[p.name] = f"{ty}::make({name})"
                ty = f"py::Dict<py::Str, {self.types.slot(slot(p.info.var).args[1])}>"
            params.append(f"{ty} {name}")
        # Python takes the method of this very class, also for an object of a subclass.
        owner = f"{self.class_ref(func.cls)}::" if func.is_overridden and not func.is_abstract else ""
        call = self.as_value(func, f"{obj}->{owner}{func.cpp_name}({', '.join(args[p.name] for p in func.params)})")
        back = "" if self.types.ret(func.ret) == "void" else "return "
        first = (func.node.args.posonlyargs + func.node.args.args)[0].arg
        meta = self.func_meta(func)
        meta = meta.replace(".params = {", f'.params = {{"{first}", ', 1) if ".params = {" in meta \
            else meta.replace(", ", f', .params = {{"{first}"}}, ', 1) if ", " in meta \
            else meta[:-1] + f', .params = {{"{first}"}}}}'
        ty = self._func_type(func)
        return Ex(f"[]({', '.join(params)}) {{ {back}{call}; }}",
                  FuncT((Var(taken), *ty.params), ty.ret), raw=True, meta=meta)

    def _attr_stubmethod(self, node: ast.Attribute, want: Optional[Type]) -> Ex:
        """xs.append or str.upper as a value."""
        stubs: list[StubFunc] = node.sym if isinstance(node.sym, list) else [node.sym]
        stub = stubs[0]
        ty = want if isinstance(want, FuncT) else self.ty(node)
        unbound = isinstance(getattr(node.value, "sym", None), StubClass)
        if "::" in stub.cpp:
            return self.stub_value(stubs, node, want)
        void = isinstance(ty, FuncT) and type_of(ty.ret) is NONE
        back = "" if void else "return "
        if unbound:
            cls: StubClass = node.value.sym
            meta = f'{{.name = "{stub.name}"}}'
            if not isinstance(ty, FuncT) or not ty.params:
                return Ex(f"[](const {cls.cpp if not cls.type_params else 'auto'}& x) "
                          f"{{ {back}x.{stub.cpp}(); }}", ty, raw=True, meta=meta)
            kinds = [self.types.slot(p) for p in ty.params]
            names = ["x"] + [f"x{i + 2}" for i in range(len(kinds) - 1)]
            call = f"x{'->' if self._is_ref(ty.params[0]) else '.'}{stub.cpp}("
            if type_of(ty.params[0]) is ANY:
                call = f'x.call_method("{stub.name}"' + (", " if names[1:] else "") \
                    if cls.type_params else f"py::cast<{cls.cpp}>(x).{stub.cpp}("
            simple = (INT, BOOL, FLOAT)
            head = ", ".join(f"{k} {n}" if type_of(p) in simple else f"const {k}& {n}"
                             for k, n, p in zip(kinds, names, ty.params))
            return Ex(f"[]({head}) {{ {back}{call}{', '.join(names[1:])}); }}", ty, raw=True,
                      meta=meta)
        recv = self.names.fresh("obj")
        arrow = "->" if self._is_ref(self.ty(node.value)) else "."
        if isinstance(ty, FuncT):
            names = [f"x{i + 1}" for i in range(len(ty.params))]
            head = ", ".join(f"{self.types.slot(p)} {n}" for p, n in zip(ty.params, names))
            for i, p in enumerate(ty.params):                  # pattern.sub called with values of any type
                kinds = {_PRIM_ANN.get(ann_name(taken[i].ann)) if i < len(taken) else None for taken in
                         ([q for q in s.params if q.kind == "pos"] for s in stubs)}
                if self.types.slot(p) == self.types.cpp(ANY) and len(kinds) == 1 and kinds <= {STR, INT, FLOAT}:
                    names[i] = self.types.convert(Ex(names[i], ANY), kinds.pop()).code
            args = ", ".join(names)
        else:
            head, args = "const auto&... x", "x..."
        source = self.own(node.value)
        code = source.code
        if source.raw and source.ty is STR:                    # `"abc".index`
            code = f"py::Str({code})"
        return self._bound(recv, code, head, f"{back}{recv}{arrow}{stub.cpp}({args})", ty,
                           f'{{.name = "{stub.name}"}}')


def _any_var():
    from ..types import Var
    return Var(ANY)


__all__ = ["CallMixin", "Part", "class_has_member"]
