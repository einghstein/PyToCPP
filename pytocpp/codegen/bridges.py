"""Overrides of py::Object's virtual functions: how the runtime sees a user class.

Each bridge connects one dynamic operation (repr, ==, hash, iteration, calls,
attributes by name...) to the typed C++ method generated from the Python one.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from ..model import ClassInfo, FuncInfo
from ..stubs import is_callable
from ..types import ANY, BOOL, FLOAT, INT, NONE, STR, Con, InstT, Type, Var, type_of
from .base import EmitterBase
from .cpptypes import slot
from .literals import string_literal
from .writer import Ex

_BINARY = {"add": "Add", "sub": "Sub", "mul": "Mul", "truediv": "TrueDiv", "floordiv": "FloorDiv",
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

    @property
    def inline(self) -> bool:
        return len(self.body) == 1 and sum(map(len, (
            self.ret, self.name, self.params, self.body[0]))) < 78


# Parameter names of the bridges: members of the same name need `this->`.
_TAKEN = {"other", "key", "value", "item", "spec", "type", "tb", "args", "op", "reflected",
          "result", "name", "that"}


def mine(name: str) -> str:
    """A member of this object, named inside a bridge."""
    return f"this->{name}" if name in _TAKEN else name


class BridgeMixin(EmitterBase):

    def bridges(self, cls: ClassInfo) -> list[Bridge]:
        out = [Bridge("py::Str", "py_type_name", body=[f"return {string_literal(cls.name)};"])]
        if not cls.module.is_main:
            out.append(Bridge("std::string_view", "py_module",
                              body=[f"return {string_literal(cls.module.name)};"]))
        own = {n: f for n, f in cls.methods.items() if not self._inherited_bridge(f)}
        for name, (ret, bridge, ty) in _SIMPLE.items():
            if name in own:
                value = self.types.convert(self._result(own[name], ""), ty)
                out.append(Bridge(ret, bridge, body=[f"return {value.code};"]))
        if "__bytes__" in own:
            value = self.types.convert(self._result(own["__bytes__"], ""), ANY)
            out.append(Bridge("bool", "py_bytes", "py::Any& result",
                              [f"result = {value.code};", "return true;"]))
        if "__len__" in own and cls.find_method("__bool__") is None:
            out.append(Bridge("bool", "py_bool", body=["return py_len() != 0;"]))
        self._comparisons(cls, own, out)
        self._containers(own, out)
        self._operators(cls, own, out)
        self._generated(cls, out)
        self._dynamic_names(cls, out)
        if any(m.split(".")[0] == "copy" for m in self.gen.program.stub_modules) and not cls.is_enum:
            self._copying(cls, out)
        return out

    def _copying(self, cls: ClassInfo, out: list[Bridge]) -> None:
        """copy.copy() and copy.deepcopy(); see the top of mod_copy.hpp."""
        name = cls.cpp_name
        fields = [f"py::copy_field({info.cpp_name}, from.{info.cpp_name}, memo);"
                  for info in cls.fields.values()]
        bases = [f"{self.class_ref(b)}::py_copy_fields(from, memo);" for b in cls.bases
                 if not b.is_stub]
        out.append(Bridge("py::Ref<py::Object>", "py_copy", "py::CopyMemo* memo",
                          ["return py::copy_object(this, memo);"]))
        unused = "" if bases or fields else "[[maybe_unused]] "
        out.append(Bridge("void", "py_copy_fields", f"{unused}const {name}& from, "
                          f"{unused}py::CopyMemo* memo", [*bases, *fields], override=False))

    @staticmethod
    def _inherited_bridge(func: FuncInfo) -> bool:
        """The base class's bridge already makes the virtual call."""
        return func.overrides is not None and func.overrides.is_overridden

    def _result(self, func: FuncInfo, args: str) -> Ex:
        return self.call_result(f"{mine(func.cpp_name)}({args})", func)

    def _base(self, cls: ClassInfo) -> str:
        """The class whose implementation an override falls back to."""
        if cls.is_enum and cls.enum_members:
            return "EnumOf"
        if cls.virtual_bases and len(cls.bases) > 1:
            first = next((b for b in cls.bases if not b.is_stub), None)
            return self.class_ref(first) if first is not None else "py::Object"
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
            signature = ", ".join(f"[[maybe_unused]] const py::Any& {n}" if i >= len(func.params) and all(p.kind != "vararg" for p in func.params)
                                  else f"const py::Any& {n}" for i, n in enumerate(names))
            body = [f"{result.code};", "return false;"] if result.void else \
                [f"return {self.truthy(result).code};"]
            out.append(Bridge("bool", "py_exit", signature, body))
        if "__call__" in own:
            out.append(Bridge("py::Any", "py_call", "const py::Args& args",
                              [f"return {self._bound_call(own['__call__'])};"]))

    def _bound_call(self, func: FuncInfo) -> str:
        """call_bound(...) for one method."""
        params = [(self.types.slot(p.info.var), p.info.cpp_name) for p in self.meta_order(func)]
        head = ", ".join(f"{t} {n}" for t, n in params)
        args = ", ".join(p.info.cpp_name for p in func.params)
        back = "" if self.types.ret(func.ret) == "void" and not func.is_generator else "return "
        signature = f"{self.return_type(func)}({', '.join(t for t, _ in params)})"
        meta = self.func_meta(func)[:-1] + ", .method = true}"
        return (f"py::call_bound<{signature}>({meta}, [&]({head}) {{ {back}this->{func.cpp_name}({args}); }}, args)")

    # -- operators ---------------------------------------------------------
    def _operators(self, cls: ClassInfo, own: dict[str, FuncInfo], out: list[Bridge]) -> None:
        body: list[str] = []
        for kind, enum in _BINARY.items():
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
            body.append(f"return {self._base(cls)}::py_binop(op, other, reflected, result);")
            out.append(Bridge("bool", "py_binop", "py::BinOp op, const py::Any& other, "
                              "bool reflected, py::Any& result", body))
        body = []
        for name, enum in _UNARY.items():
            if name in own:
                value = self.types.convert(self._result(own[name], ""), ANY)
                body += [f"if (op == py::UnaryOp::{enum}) {{", f"    result = {value.code};",
                         "    return true;", "}"]
        if body:
            body.append(f"return {self._base(cls)}::py_unary(op, result);")
            out.append(Bridge("bool", "py_unary", "py::UnaryOp op, py::Any& result", body))

    # -- dataclasses and namedtuples ---------------------------------------
    def _tuple_of(self, cls: ClassInfo, prefix: str = "") -> str:
        fields = [p for p in cls.dataclass_fields if p.compare]
        types = ", ".join(self.types.slot(p.info.var) for p in fields)
        return f"py::Tuple<{types}>{{{', '.join(prefix + p.info.cpp_name if prefix else mine(p.info.cpp_name) for p in fields)}}}"

    def _generated(self, cls: ClassInfo, out: list[Bridge]) -> None:
        if not (cls.is_dataclass or cls.is_namedtuple):
            return
        opts = cls.dataclass_opts
        shown = [p for p in cls.dataclass_fields if p.repr]
        if "__repr__" not in cls.methods and opts.get("repr", True):
            if shown:
                text = ", ".join(f"{p.name}={{!r}}" for p in shown)
                args = ", ".join(mine(p.info.cpp_name) for p in shown)
                body = f'return py::fmt("{cls.qualname or cls.name}({text})", {args});'
            else:
                body = f'return "{cls.qualname or cls.name}()";'
            out.append(Bridge("py::Str", "py_repr", body=[body]))
        if cls.is_namedtuple:
            self._namedtuple(cls, out)
            return
        name = cls.cpp_name
        same = [f"auto* that = dynamic_cast<{name}*>(other.object());",
                "if (!that || typeid(*that) != typeid(*this)) "]
        fields = [p for p in cls.dataclass_fields if p.compare]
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
        count = len(cls.dataclass_fields)
        if "__len__" not in cls.methods:
            out.append(Bridge("py::Int", "py_len", body=[f"return {count};"]))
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
    def _dynamic_names(self, cls: ClassInfo, out: list[Bridge]) -> None:
        attrs = self.gen.program.attrs_of(cls)
        methods = self.gen.program.dynamic_methods
        reads: list[tuple[str, str]] = []
        writes: list[str] = []
        not_callable: list[str] = []            # x.items(), where x.items is a dict
        for name, info in sorted(cls.fields.items()):
            if name in methods - attrs:
                if is_callable(info.var):
                    reads.append((name, mine(info.cpp_name)))
                else:
                    not_callable.append(f'if (name == "{name}") return '
                                        f"py::Any({mine(info.cpp_name)}).call_args(args);")
            if name in attrs:
                reads.append((name, mine(info.cpp_name)))
                if cls.is_namedtuple:
                    writes.append(f'if (name == "{name}") py::throw_error<py::AttributeError>('
                                  f'"can\'t set attribute");')
                    continue
                if cls.dataclass_opts.get("frozen"):
                    writes.append(f'if (name == "{name}") py::throw_error<py::AttributeError>('
                                  f'"cannot assign to field \'{name}\'");')
                    continue
                writes += [f'if (name == "{name}") {{',
                           f"    {mine(info.cpp_name)} = "
                           f"{self.types.convert(Ex('value', ANY), info.var).code};",
                           "    return;", "}"]
        for name, prop in sorted(cls.properties.items()):
            if name in attrs | methods:
                getter = self._result(prop.getter, "")
                reads.append((name, self.types.convert(getter, ANY).code))
                if prop.setter is not None:
                    value = self.types.convert(Ex("value", ANY), prop.setter.params[0].info.var)
                    writes += [f'if (name == "{name}") {{',
                               f"    {mine(prop.setter.cpp_name)}({value.code});", "    return;", "}"]
        for name, info in sorted(cls.class_attrs.items()):
            if name in methods - attrs and not is_callable(info.var):
                continue
            if name in attrs | methods and name not in cls.fields and not cls.is_enum:
                reads.append((name, mine(info.cpp_name)))
        if cls.is_dataclass and self.gen.uses_asdict:
            reads.append(("__asdict__", self.record_dict(
                cls, Ex("this", InstT(cls)), "py::Dict<py::Str, py::Any>", ANY)))
        for name, func in sorted(cls.methods.items()):
            if name in attrs and name in self.gen.method_values and not name.startswith("__"):
                reads.append((name, self._bound_method(func)))
        if cls.is_namedtuple and "_fields" in attrs:
            names = ", ".join(f'"{p.name}"' for p in cls.dataclass_fields)
            reads.append(("_fields", f"py::Any(py::VTuple<py::Str>{{{names}}})"))
        base = self._base(cls)
        if reads:
            body = [f'if (name == "{n}") return {code};' for n, code in reads]
            out.append(Bridge("py::Any", "py_getattr", "std::string_view name",
                              [*body, f"return {base}::py_getattr(name);"]))
            test = " || ".join(f'name == "{n}"' for n, _ in reads)
            out.append(Bridge("bool", "py_hasattr", "std::string_view name",
                              [f"return {test} || {base}::py_hasattr(name);"]))
        if writes:
            out.append(Bridge("void", "py_setattr", "std::string_view name, const py::Any& value",
                              [*writes, f"{base}::py_setattr(name, value);"]))
        calls = [f'if (name == "{n}") return {self._bound_call(f)};'
                 for n, f in sorted(cls.methods.items()) if n in methods
                 and f.kind in ("method", "staticmethod", "classmethod")]
        calls += not_callable
        if cls.is_namedtuple:
            calls += self._namedtuple_calls(cls, methods)
        if calls:
            out.append(Bridge("py::Any", "py_call_method",
                              "std::string_view name, const py::Args& args",
                              [*calls, f"return {base}::py_call_method(name, args);"]))

    def _namedtuple_calls(self, cls: ClassInfo, wanted: set[str]) -> list[str]:
        """The methods every namedtuple has, for values whose type is dynamic."""
        fields = cls.dataclass_fields
        own = [mine(p.info.cpp_name) for p in fields]
        out = []
        if "_replace" in wanted:
            types = [self.types.slot(p.info.var) for p in fields]
            names = [p.info.cpp_name for p in fields]
            head = ", ".join(f"{t} {n}" for t, n in zip(types, names))
            quoted = ", ".join(f'"{p.name}"' for p in fields)
            out.append(
                f'if (name == "_replace") return py::call_bound<py::Ref<{cls.cpp_name}>'
                f'({", ".join(types)})>({{.name = "{cls.name}._replace", .params = {{{quoted}}}, '
                f'.defaults = {{{", ".join(own)}}}, .kwonly = {len(fields)}, .method = true}}, '
                f'[]({head}) {{ return py::make<{cls.cpp_name}>({", ".join(names)}); }}, args);')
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
        return (f"py::func<{signature}>([self = py::self(this)]({head}) "
                f"{{ {back}self->{func.cpp_name}({args}); }}, {meta})")


__all__ = ["Bridge", "BridgeMixin", "Con", "InstT", "Var", "NONE", "type_of"]
