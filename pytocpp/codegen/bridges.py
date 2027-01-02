"""Overrides of py::Object's virtual functions: how the runtime sees a user class.

Each bridge connects one dynamic operation (repr, ==, hash, iteration, calls,
attributes by name...) to the typed C++ method generated from the Python one.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Optional, Union

from ..abcs import class_abcs
from ..model import ClassInfo, FuncInfo, StubClass, VarInfo
from ..stubs import is_callable
from ..types import ANY, BOOL, FLOAT, INT, NONE, STR, Con, InstT, Type, Var, type_of
from .attribute_order import Unordered, attribute_order
from .base import EmitterBase
from .cpptypes import slot
from .literals import string_literal
from .writer import Ex

BINARY = {"add": "Add", "sub": "Sub", "mul": "Mul", "truediv": "TrueDiv", "floordiv": "FloorDiv",
           "mod": "Mod", "pow": "Pow", "matmul": "MatMul", "and": "And", "or": "Or", "xor": "Xor",
           "lshift": "LShift", "rshift": "RShift"}
_UNARY = {"__neg__": "Neg", "__pos__": "Pos", "__invert__": "Invert", "__abs__": "Abs"}
_SIMPLE = {"__repr__": ("py::Str", "py_repr", STR), "__str__": ("py::Str", "py_str", STR),
           "__len__": ("py::Int", "py_len", INT), "__bool__": ("bool", "py_bool", BOOL),
           "__hash__": ("py::Int", "py_hash", INT), "__int__": ("py::Int", "py_int", INT),
           "__float__": ("double", "py_float", FLOAT), "__next__": ("py::Any", "py_next", ANY),
           "__enter__": ("py::Any", "py_enter", ANY)}
_ORDER = {"__lt__": "py_lt", "__le__": "py_le", "__gt__": "py_gt", "__ge__": "py_ge"}
_ANY_PARAM = "const py::Any& other"


@dataclass
class Bridge:
    ret: str
    name: str
    params: str = ""
    body: list[str] = field(default_factory=list)
    override: bool = True
    static: bool = False

    @property
    def inline(self) -> bool:
        return len(self.body) == 1 and sum(map(len, (
            self.ret, self.name, self.params, self.body[0]))) < 78


# Parameter names of the bridges: members of the same name need `this->`.
_TAKEN = {"other", "key", "value", "item", "spec", "type", "tb", "args", "op", "reflected",
          "result", "name", "that", "index"}


# Exception classes whose __init__ stores more than the arguments; an object can be of one.
OWN_ATTRIBUTES = {"OSError", "StopIteration", "SystemExit", "UnicodeDecodeError", "UnicodeEncodeError",
                  "ImportError", "AttributeError", "NameError", "SyntaxError"}
# Those with a __str__ of their own (BaseException's does the same as the last four).
OWN_STR = {"KeyError", "OSError", "UnicodeDecodeError", "UnicodeEncodeError",
            "ImportError", "AttributeError", "NameError", "SyntaxError"}


def runtime_bridges(cls: StubClass) -> list[Bridge]:
    """The bridges of a runtime exception that differ from BaseException's."""
    return [Bridge("py::Str", "py_str")] if cls.name in OWN_STR else []


def mine(name: str) -> str:
    """A member of this object, named inside a bridge."""
    return f"this->{name}" if name in _TAKEN else name


class BridgeMixin(EmitterBase):

    def bridges(self, cls: ClassInfo) -> list[Bridge]:
        out = self._own_bridges(cls)
        self._class_attribute(cls, out)
        if cls.several_bases:
            self._choices(cls, out)
        return out

    def _class_attribute(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """What `kind.name` finds when the variable `kind` holds this class."""
        program = self.gen.program
        if cls not in program.value_classes or cls.is_enum:
            return
        body = []
        for name in sorted(program.value_reads | program.all_open_attrs() | program.dynamic_methods):
            found = cls.lookup(name)
            if found is None:
                continue
            _, kind, info = found
            attr = next((c.class_attrs[name] for c in cls.mro if not c.is_stub and name in c.class_attrs), None)
            if attr is not None:
                value = self.var_name(attr) + (".get()" if attr.inherits else "")
                body.append(f'if (name == "{name}") return value = {value}, true;')
            elif kind == "method" and info.kind in ("staticmethod", "classmethod") and not info.name.startswith("__"):
                value = self.types.convert(self.callable(info, f"{self.class_ref(info.cls)}::{info.cpp_name}"), ANY,
                                           explicit=True)
                body.append(f'if (name == "{name}") return value = {value.code}, true;')
            elif kind in ("method", "property") or cls.is_dataclass and any(
                    p.name == name and p.default is not None for p in cls.dataclass_fields):
                body.append(f'if (name == "{name}") py::throw_error<py::NotImplementedError>("{cls.name}.{name} '
                            'cannot be read from a class held in a variable");')
        if body:
            out.append(Bridge("bool", "py_class_attribute", "std::string_view name, [[maybe_unused]] py::Any& value",
                              [*body, "return false;"], override=False, static=True))

    def _choices(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """Bridges that several bases have: C++ calls them ambiguous, Python takes the
        first in the MRO."""
        done = {b.name for b in out}
        found: dict[str, list[tuple[Union[ClassInfo, StubClass], Bridge]]] = {}
        for base in cls.mro[1:]:
            for bridge in runtime_bridges(base) if base.is_stub else self._own_bridges(base):
                if bridge.override and bridge.name not in done:
                    found.setdefault(bridge.name, []).append((base, bridge))
        for name, places in found.items():
            tops = [(c, b) for c, b in places
                    if not any(c is not d and c in d.mro for d, _ in places)]
            if len(tops) < 2:
                continue
            bridge = tops[0][1]
            args = ", ".join(p.split()[-1].lstrip("&*") for p in bridge.params.split(", ") if p)
            calls = [f"{self.class_ref(c)}::{name}({args})" for c, _ in tops]
            if name not in ("py_binop", "py_unary", "py_ibinop"):       # these say "not mine"
                calls = calls[:1]
            back = "" if bridge.ret == "void" else "return "
            out.append(Bridge(bridge.ret, name, bridge.params.replace("[[maybe_unused]] ", ""),
                              [f"{back}{' || '.join(calls)};"]))

    def _own_bridges(self, cls: ClassInfo) -> list[Bridge]:
        out = [Bridge("py::Str", "py_type_name", body=[f"return {string_literal(cls.name)};"])]
        if cls.qualname != cls.name:
            out.append(Bridge("py::Str", "py_type_qualname",
                              body=[f"return {string_literal(cls.qualname)};"]))
        foreign = cls.is_exception or any(c.is_stub and c.module not in ("builtins", "enum", "abc", "typing") for c in cls.mro)
        if foreign or any(not c.is_stub and not c.module.is_main for c in cls.mro):
            name = "__main__" if cls.module.is_main else cls.module.name
            out.append(Bridge("std::string_view", "py_module",
                              body=[f"return {string_literal(name)};"]))
        own = {n: f for n, f in cls.methods.items() if not self._inherited_bridge(f)}
        for name, (ret, bridge, ty) in _SIMPLE.items():
            if name in own:
                value = self.types.convert(self._result(own[name], ""), ty)
                out.append(Bridge(ret, bridge, body=[f"return {value.code};"]))
        if "__bytes__" in own:
            value = self.types.convert(self._result(own["__bytes__"], ""), ANY)
            out.append(Bridge("bool", "py_bytes", "py::Any& result",
                              [f"result = {value.code};", "return true;"]))
        if "__index__" in own:
            value = self.types.convert(self._result(own["__index__"], ""), INT, explicit=True)
            out.append(Bridge("bool", "py_index", "py::Int& result",
                              [f"result = {value.code};", "return true;"]))
        if "__len__" in own and cls.find_method("__bool__") is None:
            out.append(Bridge("bool", "py_bool", body=["return py_len() != 0;"]))
        self._comparisons(cls, own, out)
        self._containers(own, out)
        self._operators(cls, own, out)
        self._generated(cls, out)
        self._based_on_container(cls, out)
        self._dynamic_names(cls, out)
        abcs = class_abcs(cls)
        if (self.gen.asks_abcs or "Mapping" in abcs) and (abcs := sorted(abcs)) != ["Hashable"]:
            tests = " || ".join(f'abc == "{name}"' for name in abcs) or "false"
            unused = "" if abcs else "[[maybe_unused]] "
            out.append(Bridge("bool", "py_is_a", f"{unused}std::string_view abc", [f"return {tests};"]))
        if cls in self.gen.program.listed_classes:
            self._listing(cls, out)
        if any(m.split(".")[0] == "copy" for m in self.gen.program.stub_modules) and not cls.is_enum:
            self._copying(cls, out)
        if "pickle" in self.gen.program.stub_modules and not cls.is_enum:
            self._pickling(cls, out)
        return out

    def _pickling(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """The attributes for pickle; see the top of mod_pickle.hpp."""
        if cls.is_namedtuple:
            names = [(i.cpp_name, self.types.slot(i.var)) for i in cls.fields.values()]
            items = ", ".join(f"py::Any({n})" for n, _ in names)
            out.append(Bridge("py::VTuple<py::Any>", "py_items", "", [f"return py::VTuple<py::Any>{{{items}}};"],
                              override=False))
            made = ["const auto x = py::cast<py::VTuple<py::Any>>(items);", f"const py::Ref<{cls.cpp_name}> made(new {cls.cpp_name}());",
                    *(f"from.restore(made->{n}, x[{i}]);" for i, (n, _) in enumerate(names)), "return made;"]
            out.append(Bridge(f"py::Ref<{cls.cpp_name}>", "py_from_items",
                              "const py::Any& items, py::pickle::Loader& from", made, override=False, static=True))
            return
        bases = [self.class_ref(b) for b in cls.bases if not b.is_stub]
        fields = list(cls.fields.values())
        unused = "" if bases or fields else "[[maybe_unused]] "
        out.append(Bridge("void", "py_get_state", f"{unused}py::pickle::Pickler& to",
                          [*(f"{b}::py_get_state(to);" for b in bases),
                           *(f"to.field({string_literal(i.name)}, {i.cpp_name});" for i in fields)], override=False))
        out.append(Bridge("bool", "py_set_state", f"{unused}std::string_view field, {unused}const py::Any& value, "
                          f"{unused}py::pickle::Loader& from",
                          [*(f"if (field == {string_literal(i.name)}) return from.restore({mine(i.cpp_name)}, value), true;" for i in fields),
                           *(f"if ({b}::py_set_state(field, value, from)) return true;" for b in bases), "return false;"],
                          override=False))

    def _listing(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """The attributes for vars(x), one by one."""
        params = "std::size_t index, py::Str& name, py::Any& value"
        try:
            order = attribute_order(self.gen.program, cls)
        except Unordered as reason:                           # only reached by values of dynamic type
            text = string_literal(f"vars() is not supported here: {reason}")
            out.append(Bridge("bool", "py_var", "std::size_t, py::Str&, py::Any&",
                              [f"py::throw_error<py::RuntimeError>({text});"]))
            return
        text = string_literal(f"vars() is not supported before {cls.name}.__init__() has finished")
        body = [f"if (!py_finished) py::throw_error<py::RuntimeError>({text});"]
        if not order:
            out.append(Bridge("bool", "py_var", "std::size_t, py::Str&, py::Any&", [*body, "return false;"]))
            return
        body.append("switch (index) {")
        for i, (name, info) in enumerate(order):
            value = self.types.convert(Ex(self.shown(info), slot(info.var)), ANY)
            body.append(f"    case {i}: name = {string_literal(name)}; value = {value.code}; return true;")
        out.append(Bridge("bool", "py_var", params, [*body, "    default: return false;", "}"]))

    def _copying(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """copy.copy() and copy.deepcopy(); see the top of mod_copy.hpp."""
        name = cls.cpp_name
        fields = [f"py::copy_field({info.cpp_name}, from.{info.cpp_name}, memo);" if key != "_contents" else
                  f"if (memo) py::copy_field({info.cpp_name}, from.{info.cpp_name}, memo); "
                  f"else {info.cpp_name} = from.{info.cpp_name}.copy();" for key, info in cls.fields.items()]
        if cls.container:                                     # CPython fills the copy through these methods
            asked = ("append", "extend", "__iter__") if cls.container == "list" else ("__setitem__", "__iter__", "items")
            for method in asked:
                func = cls.find_method(method)
                if func is not None and func.cls is not None and getattr(func.cls.node, "container", None) is None:
                    text = f"copying a '{cls.name}', whose class defines {method}, is not supported"
                    fields = [f"py::throw_error<py::NotImplementedError>({string_literal(text)});"]
                    break
        bases = [f"{self.class_ref(b)}::py_copy_fields(from, memo);" for b in cls.bases
                 if not b.is_stub]
        out.append(Bridge("py::Ref<py::Object>", "py_copy", "py::CopyMemo* memo",
                          [*self._copy_hooks(cls), "return py::copy_object(this, memo);"]))
        unused = "" if bases or fields else "[[maybe_unused]] "
        out.append(Bridge("void", "py_copy_fields", f"{unused}const {name}& from, "
                          f"{unused}py::CopyMemo* memo", [*bases, *fields], override=False))

    def _copy_hooks(self, cls: ClassInfo) -> list[str]:
        """The copy module asks __getattr__ for __deepcopy__ and __setstate__, the latter on an object without fields."""
        hook = cls.find_method("__getattr__")
        if hook is None or hook.kind != "method" or cls.find_method("__copy__") or cls.find_method("__deepcopy__"):
            return []
        text = f"copying a '{cls.name}', whose class defines __getattr__, is not supported"
        refuse = f"py::throw_error<py::NotImplementedError>({string_literal(text)});"
        if any(key != "_contents" for c in cls.mro if not c.is_stub for key in c.fields):
            return [refuse]
        answer = self.types.convert(self._result(hook, 'py::Str("__deepcopy__")'), ANY).code
        return ["if (memo) {", "    bool found = false;", "    try {", f"        found = !py::is_none(py::Any({answer}));",
                "    } catch (const py::Raised& error) {", "        if (!error.is<py::AttributeError>()) throw;", "    }",
                f"    if (found) {refuse}", "}"]

    @staticmethod
    def _inherited_bridge(func: FuncInfo) -> bool:
        """The base class's bridge already makes the virtual call."""
        return func.overrides is not None and func.overrides.is_overridden

    @staticmethod
    def shown(info: VarInfo) -> str:
        """The value of a field or class attribute of this object."""
        return mine(info.cpp_name) + (".get()" if info.inherits else "")

    def _result(self, func: FuncInfo, args: str) -> Ex:
        return self.call_result(f"{mine(func.cpp_name)}({args})", func)

    def _base(self, cls: ClassInfo) -> str:
        """The class whose implementation an override falls back to."""
        if cls.is_enum and cls.enum_members:
            return "EnumOf"
        for base in cls.bases:
            if not base.is_stub or not base.is_object:
                return self.class_ref(base)
        return "py::Object"

    def _accepts(self, param: Type, name: str = "other") -> tuple[Optional[str], str]:
        """(test that an Any fits the parameter, the converted argument)."""
        if param is ANY:
            return None, name
        ty = self.types.cpp(param)
        return f"{name}.is<{ty}>()", f"py::cast<{ty}>({name})"

    # -- == < hash ---------------------------------------------------------
    def _comparisons(self, cls: ClassInfo, own: dict[str, FuncInfo], out: list[Bridge]) -> None:
        for name, bridge in {"__eq__": "py_eq", **_ORDER}.items():
            func = own.get(name)
            if func is None or not func.params:
                continue
            test, arg = self._accepts(slot(func.params[0].info.var))
            body = [f"return {self.truthy(self._result(func, arg)).code};"]
            if test is not None:
                body.insert(0, f"if (!{test}) return {self._base(cls)}::{bridge}(other);")
            out.append(Bridge("bool", bridge, _ANY_PARAM, body))
        if "__eq__" in own and "__hash__" not in cls.methods and not cls.is_dataclass:
            out.append(self._unhashable(cls))
        if cls.total_ordering:
            root = next((n for n in _ORDER if n in cls.methods), None)
            rules = {
                "__lt__": {"py_gt": "!py_lt(other) && !py_eq(other)",
                           "py_le": "py_lt(other) || py_eq(other)", "py_ge": "!py_lt(other)"},
                "__le__": {"py_ge": "!py_le(other) || py_eq(other)",
                           "py_lt": "py_le(other) && !py_eq(other)", "py_gt": "!py_le(other)"},
                "__gt__": {"py_lt": "!(py_gt(other) || py_eq(other))",
                           "py_ge": "py_gt(other) || py_eq(other)", "py_le": "!py_gt(other)"},
                "__ge__": {"py_le": "!py_ge(other) || py_eq(other)",
                           "py_gt": "py_ge(other) && !py_eq(other)", "py_lt": "!py_ge(other)"},
            }
            for bridge, rule in rules.get(root or "", {}).items():
                if bridge not in (_ORDER[n] for n in _ORDER if n in cls.methods):
                    out.append(Bridge("bool", bridge, _ANY_PARAM, [f"return {rule};"]))

    @staticmethod
    def _unhashable(cls: ClassInfo) -> Bridge:
        return Bridge("py::Int", "py_hash",
                      body=[f'py::throw_error<py::TypeError>("unhashable type: \'{cls.name}\'");'])

    # -- containers and calls ----------------------------------------------
    def _containers(self, own: dict[str, FuncInfo], out: list[Bridge]) -> None:
        def params(func: FuncInfo, *names: str) -> str:
            return ", ".join(self.types.convert(Ex(n, ANY), p.info.var).code
                             for n, p in zip(names, func.params))

        if "__contains__" in own:
            func = own["__contains__"]
            test, arg = self._accepts(slot(func.params[0].info.var), "item")
            body = [f"return {self.truthy(self._result(func, arg)).code};"]
            if test is not None:
                body.insert(0, f"if (!{test}) return false;")
            out.append(Bridge("bool", "py_contains", "const py::Any& item", body))
        if "__getitem__" in own:
            func = own["__getitem__"]
            value = self.types.convert(self._result(func, params(func, "key")), ANY)
            out.append(Bridge("py::Any", "py_getitem", "const py::Any& key",
                              [f"return {value.code};"]))
        if "__setitem__" in own:
            func = own["__setitem__"]
            out.append(Bridge("void", "py_setitem", "const py::Any& key, const py::Any& value",
                              [f"{self._result(func, params(func, 'key', 'value')).code};"]))
        if "__delitem__" in own:
            func = own["__delitem__"]
            out.append(Bridge("void", "py_delitem", "const py::Any& key",
                              [f"{self._result(func, params(func, 'key')).code};"]))
        if "__iter__" in own:
            out.append(Bridge("py::Iter<py::Any>", "py_iter",
                              body=[f"return py::cast<py::Iter<py::Any>>({own['__iter__'].cpp_name}());"]))
        if "__format__" in own:
            func = own["__format__"]
            value = self.types.convert(self._result(func, "spec"), STR)
            out.append(Bridge("py::Str", "py_format", "const py::Str& spec",
                              [f"return {value.code};"]))
        if "__exit__" in own:
            func = own["__exit__"]
            names = ["type", "value", "tb"]
            result = self._result(func, ", ".join(self.exit_args(func, [Ex(n, ANY) for n in names])))
            used = 3 if any(p.kind == "vararg" for p in func.params) else len(func.params)
            signature = ", ".join(f"{'' if i < used else '[[maybe_unused]] '}const py::Any& {n}"
                                  for i, n in enumerate(names))
            body = [f"{result.code};", "return false;"] if result.void else \
                [f"return {self.truthy(result).code};"]
            out.append(Bridge("bool", "py_exit", signature, body))
        if "__call__" in own:
            out.append(Bridge("py::Any", "py_call", "const py::Args& args",
                              [f"return {self._bound_call(own['__call__'])};"]))

    def _bound_call(self, func: FuncInfo) -> str:
        """call_bound(...) for one method."""
        return self.bound_call(func, f"this->{func.cpp_name}", "args")

    def method_meta(self, func: FuncInfo) -> str:
        """The py::FuncMeta of a method, made only once when it is always the same."""
        meta = self.func_meta(func)[:-1] + ", .method = true}"
        if meta.startswith('{.name = "') and all(p.default is None or isinstance(p.default, ast.Constant) for p in func.params):
            return f"PYRT_META({meta})"
        return meta

    def bound_call(self, func: FuncInfo, name: str, given: str) -> str:
        """Calls ``name``, a method like ``func``, with the arguments in a py::Args."""
        params = [(self.types.slot(p.info.var), p.info.cpp_name) for p in self.meta_order(func)]
        head = ", ".join(f"{t} {n}" for t, n in params)
        args = ", ".join(p.info.cpp_name for p in func.params)
        back = "" if self.types.ret(func.ret) == "void" and not func.is_generator else "return "
        ret = "py::Any" if func.is_contextmanager else self.return_type(func)
        signature = f"{ret}({', '.join(t for t, _ in params)})"
        meta = self.method_meta(func)
        call = self.as_value(func, f"{name}({args})")
        return f"py::call_bound<{signature}>({meta}, [&]({head}) {{ {back}{call}; }}, {given})"

    # -- operators ---------------------------------------------------------
    def _operators(self, cls: ClassInfo, own: dict[str, FuncInfo], out: list[Bridge]) -> None:
        body: list[str] = []
        for kind, enum in BINARY.items():
            for name, reflected in ((f"__{kind}__", False), (f"__r{kind}__", True)):
                func = own.get(name)
                if func is None or not func.params:
                    continue
                test, arg = self._accepts(slot(func.params[0].info.var))
                value = self.types.convert(self._result(func, arg), ANY)
                tests = [f"op == py::BinOp::{enum}", "reflected" if reflected else "!reflected"]
                body += [f"if ({' && '.join(tests + ([test] if test else []))}) {{",
                         f"    result = {value.code};", "    return true;", "}"]
        if body:
            body.append(self._base_operator(cls, "py_binop(op, other, reflected, result)"))
            out.append(Bridge("bool", "py_binop", "py::BinOp op, const py::Any& other, "
                              "bool reflected, py::Any& result", body))
        body = []
        for kind, enum in BINARY.items():                     # `a += b` where a is a py::Any
            func = own.get(f"__i{kind}__")
            if func is None or not func.params:
                continue
            test, arg = self._accepts(slot(func.params[0].info.var))
            value = self.types.convert(self._result(func, arg), ANY)
            tests = [f"op == py::BinOp::{enum}", *([test] if test else [])]
            body += [f"if ({' && '.join(tests)}) {{", f"    result = {value.code};", "    return true;", "}"]
        if body:
            body.append(self._base_operator(cls, "py_ibinop(op, other, result)"))
            out.append(Bridge("bool", "py_ibinop", "py::BinOp op, const py::Any& other, py::Any& result", body))
        body = []
        for name, enum in _UNARY.items():
            if name in own:
                value = self.types.convert(self._result(own[name], ""), ANY)
                body += [f"if (op == py::UnaryOp::{enum}) {{", f"    result = {value.code};",
                         "    return true;", "}"]
        if body:
            body.append(self._base_operator(cls, "py_unary(op, result)"))
            out.append(Bridge("bool", "py_unary", "py::UnaryOp op, py::Any& result", body))

    def _base_operator(self, cls: ClassInfo, call: str) -> str:
        bases = [self.class_ref(b) for b in cls.bases] if cls.several_bases else [self._base(cls)]
        return f"return {' || '.join(f'{b}::{call}' for b in bases)};"

    # -- dataclasses and namedtuples ---------------------------------------
    def _tuple_of(self, cls: ClassInfo, prefix: str = "") -> str:
        fields = [p for p in cls.stored_fields if p.compare]
        types = ", ".join(self.types.slot(p.info.var) for p in fields)
        names = [p.info.cpp_name for p in fields]
        values = ", ".join(prefix + n if prefix else mine(n) for n in names)
        return f"py::Tuple<{types}>{{{values}}}"

    def _based_on_container(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """What a class based on list or dict has from there; see container_classes.py."""
        kind = getattr(cls.node, "container", None)
        reads = [n for n in ("__iter__", "items", "keys") if n in cls.methods]
        if kind is None:
            if cls.container and reads:                       # CPython calls these where ours would not
                text = f"the C++ library cannot read a '{cls.name}' here, because its class has its own {reads[0]}()"
                out.append(Bridge("py::Any", "py_contents", body=[
                    f"py::throw_error<py::NotImplementedError>({string_literal(text)});"]))
            if cls.container in ("list", "dict") and "__repr__" in cls.methods:
                out.append(Bridge("bool", "py_plain_repr", body=["return false;"]))
            return
        items = mine("_contents")
        if kind in ("list", "dict"):
            out.append(Bridge("bool", "py_plain_repr", body=["return true;"]))
        out.append(Bridge("std::string_view", "py_container", body=[f'return "{kind}";']))
        if cls in self.gen.program.reachable:
            out.append(Bridge("py::Any", "py_contents", body=[f"return py::Any({items});"]))
        out.append(Bridge("bool", "py_eq", _ANY_PARAM, [f"return py::eq({items}, other);"]))
        if kind == "list":
            for name, bridge in _ORDER.items():
                out.append(Bridge("bool", bridge, _ANY_PARAM, [f"return py::{name.strip('_')}({items}, other);"]))
        out.append(Bridge("py::Int", "py_hash", body=[
            'py::throw_error<py::TypeError>("unhashable type: \'" + py_type_name().to_std() + "\'");']))

    def _generated(self, cls: ClassInfo, out: list[Bridge]) -> None:
        if getattr(cls.node, "is_tuple_class", False):
            out.append(Bridge("bool", "py_is_tuple", body=["return true;"]))
        if not (cls.is_dataclass or cls.is_namedtuple):
            return
        opts = cls.dataclass_opts
        shown = [p for p in cls.stored_fields if p.repr]
        if "__repr__" not in cls.methods and opts.get("repr", True):
            name = cls.name if cls.is_namedtuple else cls.qualname
            if shown:
                text = ", ".join(f"{p.name}={{!r}}" for p in shown)
                args = ", ".join(mine(p.info.cpp_name) for p in shown)
                body = f'return py::fmt("{name}({text})", {args});'
            else:
                body = f'return "{name}()";'
            if cls.all_subclasses():                          # it shows their own name
                own = "py_type_name()" if cls.is_namedtuple else "py_type_qualname()"
                body = f'return py::fmt("{{}}({text})", {own}, {args});' if shown else f'return {own} + "()";'
            out.append(Bridge("py::Str", "py_repr", body=[body]))
        if cls.is_namedtuple:
            self._namedtuple(cls, out)
            return
        name = cls.cpp_name
        same = [f"auto* that = dynamic_cast<{name}*>(other.object());",
                "if (!that || typeid(*that) != typeid(*this)) "]
        fields = [p for p in cls.stored_fields if p.compare]
        equal = opts.get("eq", True)
        if equal and "__eq__" not in cls.methods:
            tests = [f"{mine(p.info.cpp_name)} == that->{p.info.cpp_name}" for p in fields]
            out.append(Bridge("bool", "py_eq", _ANY_PARAM,
                              [same[0], same[1] + "return false;",
                               f"return {' && '.join(tests) or 'true'};"]))
        if opts.get("order"):
            for method, bridge in _ORDER.items():
                if method in cls.methods:
                    continue
                sign = {"py_lt": "<", "py_le": "<=", "py_gt": ">", "py_ge": ">="}[bridge]
                out.append(Bridge("bool", bridge, _ANY_PARAM, [
                    same[0], same[1] + f"return py::Object::{bridge}(other);",
                    f"return {self._tuple_of(cls)} {sign} {self._tuple_of(cls, 'that->')};"]))
        if "__hash__" not in cls.methods and (equal or "__eq__" in cls.methods):
            if opts.get("unsafe_hash") or (equal and opts.get("frozen")):
                out.append(Bridge("py::Int", "py_hash",
                                  body=[f"return py::hash({self._tuple_of(cls)});"]))
            elif equal:
                out.append(self._unhashable(cls))

    def _namedtuple(self, cls: ClassInfo, out: list[Bridge]) -> None:
        out.append(Bridge("bool", "py_is_tuple", body=["return true;"]))
        count = len(cls.dataclass_fields)
        if "__len__" not in cls.methods:
            out.append(Bridge("py::Int", "py_len", body=[f"return {count};"]))
            if "__bool__" not in cls.methods:
                out.append(Bridge("bool", "py_bool", body=[f"return {'true' if count else 'false'};"]))
        out.append(Bridge("py::Any", "py_getitem", "const py::Any& key",
                          ["return py::Any(__iter__()).getitem(key);"]))
        out.append(Bridge("py::Iter<py::Any>", "py_iter",
                          body=["return py::cast<py::Iter<py::Any>>(__iter__());"]))
        for name, bridge, sign in (("__eq__", "py_eq", "=="), ("__lt__", "py_lt", "<"),
                                   ("__le__", "py_le", "<="), ("__gt__", "py_gt", ">"),
                                   ("__ge__", "py_ge", ">=")):
            if name in cls.methods:
                continue
            word = {"==": "eq", "<": "lt", "<=": "le", ">": "gt", ">=": "ge"}[sign]
            out.append(Bridge("bool", bridge, _ANY_PARAM, [
                f"if (auto* that = dynamic_cast<{cls.cpp_name}*>(other.object())) "
                f"return __iter__() {sign} that->__iter__();",
                f"return py::{word}(__iter__(), other);"]))
        if "__hash__" not in cls.methods:
            out.append(Bridge("py::Int", "py_hash", body=["return py::hash(__iter__());"]))

    # -- attributes by name ------------------------------------------------
    def _members(self, cls: ClassInfo) -> tuple[dict, dict, dict, dict]:
        """Fields, properties, class attributes and methods to be reached by name: those of
        this class, and with several bases also theirs, because one of them has no way on
        to the next."""
        if not cls.several_bases:
            return cls.fields, cls.properties, cls.class_attrs, cls.methods
        tables: dict[str, dict] = {"field": {}, "property": {}, "classattr": {}, "method": {}}
        for base in cls.mro:
            for name in [] if base.is_stub else [*base.fields, *base.properties,
                                                 *base.class_attrs, *base.methods]:
                _, kind, info = cls.lookup(name)
                tables[kind][name] = info
        return tuple(tables.values())           # type: ignore[return-value]

    def _dynamic_names(self, cls: ClassInfo, out: list[Bridge]) -> None:
        attrs = self.gen.program.attrs_of(cls)
        methods = self.gen.program.dynamic_methods
        fields, properties, class_attrs, own_methods = self._members(cls)
        lost: list[str] = []                    # the types of these were not made ready for dynamic use
        if cls not in self.gen.program.reachable:
            lost = sorted((attrs | methods) & {*fields, *properties, *class_attrs, *own_methods})
            attrs, methods = set(), set()
        guard = [f'py::unreachable("{cls.name}", name, {{{", ".join(string_literal(n) for n in lost)}}});'] * bool(lost)
        reads: list[tuple[str, str]] = []
        writes: list[str] = []
        not_callable: list[str] = []            # x.items(), where x.items is a dict
        for name, info in sorted(fields.items()):
            if name in methods - attrs:
                if is_callable(info.var):
                    reads.append((name, self.shown(info)))
                    if any(not c.is_stub and name in c.methods for c in cls.mro):    # else the method is found first
                        not_callable.append(f'if (name == "{name}" && !py::is_none({mine(info.cpp_name)})) return '
                                            f"py::Any({self.shown(info)}).call_args(args);")
                else:
                    not_callable.append(f'if (name == "{name}") return '
                                        f"py::Any({self.shown(info)}).call_args(args);")
            if name in attrs:
                reads.append((name, self.shown(info)))
                if cls.is_namedtuple:
                    writes.append(f'if (name == "{name}") py::throw_error<py::AttributeError>('
                                  f'"can\'t set attribute");')
                    continue
                if cls.dataclass_opts.get("frozen"):
                    writes.append(f'if (name == "{name}") py::throw_error<py::FrozenInstanceError>('
                                  f'"cannot assign to field \'{name}\'");')
                    continue
                writes += [f'if (name == "{name}") {{',
                           f"    {mine(info.cpp_name)} = "
                           f"{self.types.convert(Ex('value', ANY), info.var).code};",
                           "    return;", "}"]
        for name, prop in sorted(properties.items()):
            if name in attrs | methods:
                getter = self._result(prop.getter, "")
                reads.append((name, self.types.convert(getter, ANY).code))
                if prop.setter is not None:
                    value = self.types.convert(Ex("value", ANY), prop.setter.params[0].info.var)
                    writes += [f'if (name == "{name}") {{',
                               f"    {mine(prop.setter.cpp_name)}({value.code});", "    return;", "}"]
        for name, info in sorted(class_attrs.items()):
            if name in methods - attrs and not is_callable(info.var):
                continue
            if name in attrs | methods and name not in self._field_names(cls) and not cls.is_enum:
                reads.append((name, self.shown(info) if info.owner is cls else
                              self.var_name(info) + (".get()" if info.inherits else "")))
        if cls.is_dataclass and "dataclass_asdict" in self.gen.record_calls:
            reads.append(("__asdict__", self.record_dict(
                cls, Ex("this", InstT(cls)), "py::Dict<py::Str, py::Any>", ANY)))
        asked = self.gen.record_calls & {"dataclass_fields", "dataclass_fields_of", "dataclass_is"}
        if cls.is_dataclass and asked and (asked != {"dataclass_fields"} or self.has_relatives(cls)):
            reads.append(("__fields__", self.field_list(cls)))
        for name, func in sorted(own_methods.items()):
            if name in attrs and name in self.gen.method_values and not name.startswith("__"):
                reads.append((name, self._bound_method(func)))
        if cls.is_namedtuple and "_fields" in attrs:
            names = ", ".join(f'"{p.name}"' for p in cls.dataclass_fields)
            reads.append(("_fields", f"py::Any(py::VTuple<py::Str>{{{names}}})"))
        base = self._base(cls)
        if cls.several_bases:                   # everything the user's bases have is listed above
            base = next((self.class_ref(b) for b in cls.stub_bases()
                         if b.name in OWN_ATTRIBUTES or not b.is_exception),
                        "py::BaseException" if cls.is_exception else "py::Object")
        hook, special = own_methods.get("__getattr__"), 'name.starts_with("__") && name.ends_with("__")'
        asked = ""
        if hook is not None and hook.kind == "method":        # only for what the object does not have
            asked = self.types.convert(self._result(hook, "py::Str(name)"), ANY).code
        if reads or guard or asked:
            body = guard + [f'if (name == "{n}") return {code};' for n, code in reads]
            last = f"return {base}::py_getattr(name);"
            if asked:                                         # the runtime asks for names like __round__ itself
                tried = [] if base == "py::Object" else ["try {", f"    {last}", "} catch (const py::Raised& error) {",
                                                         "    if (!error.is<py::AttributeError>()) throw;", "}"]
                body += [f"if ({special}) {last}", *tried, *self._left_out(cls)]
                last = f"return {asked};"
            out.append(Bridge("py::Any", "py_getattr", "std::string_view name", [*body, last]))
        by_name = "dataclass_replace_by_name" in self.gen.record_calls
        copies = cls.is_dataclass and (by_name or "dataclass_replace" in self.gen.record_calls and self.has_relatives(cls))
        known = ["__replace__"] * copies + [n for n, _ in reads] + ["__call__"] * ("__call__" in own_methods)      # for callable(x)
        known += [n for n in sorted(own_methods) if n in attrs and n.startswith("__") and n not in known]
        if known or guard:
            # py::Object would ask py_getattr() and catch its exception, which takes microseconds.
            hooks = any("__getattr__" in c.methods for c in (cls, *cls.all_subclasses()))      # must be asked
            rest = ('py::detail::type_has("", name)' if base == "py::Object" and not cls.several_bases and not guard and not hooks
                    else f"{base}::py_hasattr(name)")
            test = " || ".join([*(f'name == "{n}"' for n in known), rest])
            out.append(Bridge("bool", "py_hasattr", "std::string_view name", [*guard, f"return {test};"]))
        setter = own_methods.get("__setattr__")
        if setter is not None:
            value = self.types.convert(Ex("value", ANY), setter.params[1].info.var).code
            out.append(Bridge("void", "py_setattr", "std::string_view name, const py::Any& value",
                              [*guard, f"{self._result(setter, f'py::Str(name), {value}').code};"]))
        elif cls.find_method("__setattr__") is None and (writes or guard):
            out.append(Bridge("void", "py_setattr", "std::string_view name, const py::Any& value",
                              [*guard, *writes, f"{base}::py_setattr(name, value);"]))
        calls = [f'if (name == "{n}") return {self._bound_call(f)};'
                 for n, f in sorted(own_methods.items()) if n in methods
                 and f.kind in ("method", "staticmethod", "classmethod")]
        calls = guard + calls + not_callable
        if cls.is_namedtuple:
            calls += self._namedtuple_calls(cls, methods)
        if copies:
            fixed = " || ".join(f'n == "{p.name}"' for p in cls.dataclass_fields if not p.init)
            if fixed:
                calls.append(f'if (name == "__replace__") for (const auto& [n, x] : args.kw) if ({fixed}) '
                             'py::throw_error<py::TypeError>("field " + n.to_std() + " is declared with init=False, '
                             'it cannot be specified with replace()");')
            if "__init__" in cls.methods:
                calls.append(f'if (name == "__replace__") py::throw_type_error("replace() is not supported for '
                             f"'{cls.name}', which has its own __init__\");")
            else:
                calls += self._replace_call(cls, "__replace__", f"{cls.name}.__init__")
        if asked:
            above = sorted({n for c in cls.mro[1:] for n in (
                c.methods if c.is_stub else (*c.methods, *c.fields, *c.properties, *c.class_attrs)) if not n.startswith("__")})
            known = " && ".join([f"!({special})", *(f'name != "{n}"' for n in above)])
            calls.append(f"if ({known}) return py_getattr(name).call_args(args);")
        if calls:
            out.append(Bridge("py::Any", "py_call_method",
                              "std::string_view name, const py::Args& args",
                              [*calls, f"return {base}::py_call_method(name, args);"]))

    def _left_out(self, cls: ClassInfo) -> list[str]:
        """Methods of dict or list that the C++ class does not have, because nothing mentions them."""
        like = {None: object, "list": list}.get(cls.container, dict)
        names = [n for n in dir(like) if not n.startswith("__") and cls.find_method(n) is None]
        if not names:
            return []
        text = string_literal(f" of '{cls.name}' objects is not in the C++ program")
        return [f"for (const char* missing : {{{', '.join(map(string_literal, names))}}})",
                f"    if (name == missing) py::throw_error<py::NotImplementedError>(std::string(name) + {text});"]

    def _replace_call(self, cls: ClassInfo, method: str, shown: str) -> list[str]:
        """A copy of an object whose class is only known at run time."""
        fields = [p for p in cls.dataclass_fields if p.init]
        types = [self.types.slot(p.info.var) for p in fields]
        names = [p.info.cpp_name for p in fields]
        head = ", ".join(f"{t} {n}" for t, n in zip(types, names))
        quoted = ", ".join(f'"{p.name}"' for p in fields)
        own = ", ".join(mine(n) for n in names)
        return [f'if (name == "{method}") return py::call_bound<py::Ref<{cls.cpp_name}>'
                f'({", ".join(types)})>({{.name = "{shown}", .params = {{{quoted}}}, '
                f'.defaults = {{{own}}}, .kwonly = {len(fields)}, .method = true}}, '
                f'[]({head}) {{ return py::make<{cls.cpp_name}>({", ".join(names)}); }}, args);']

    def _namedtuple_calls(self, cls: ClassInfo, wanted: set[str]) -> list[str]:
        """The methods every namedtuple has, for values whose type is dynamic."""
        fields = cls.dataclass_fields
        own = [mine(p.info.cpp_name) for p in fields]
        out = []
        if "_replace" in wanted:
            out += self._replace_call(cls, "_replace", f"{cls.name}._replace")
        if "_asdict" in wanted:
            items = ", ".join(f'{{"{p.name}", {o}}}' for p, o in zip(fields, own))
            out.append(f'if (name == "_asdict") return py::Any(py::Dict<py::Any, py::Any>{{{items}}});')
        for name in ("count", "index"):
            if name in wanted and name not in cls.methods:
                out.append(f'if (name == "{name}") '
                           "return py::Any(__iter__()).object()->py_call_method(name, args);")
        return out

    def _bound_method(self, func: FuncInfo) -> str:
        params = [(self.types.slot(p.info.var), p.info.cpp_name) for p in self.meta_order(func)]
        head = ", ".join(f"{t} {n}" for t, n in params)
        args = ", ".join(p.info.cpp_name for p in func.params)
        back = "" if self.types.ret(func.ret) == "void" else "return "
        meta = self.func_meta(func)[:-1] + ", .method = true}"
        signature = self.types.signature(self._func_type(func))
        recv = f"const auto& self{', ' if head else ''}"
        return (f"py::bound<{signature}>(py::self(this), []({recv}{head}) "
                f"{{ {back}{self.as_value(func, f'self->{func.cpp_name}({args})')}; }}, {meta})")


__all__ = ["Bridge", "BridgeMixin", "Con", "InstT", "Var", "NONE", "type_of"]
