"""Builtins that codegen handles by name: print, isinstance, type, getattr..."""
from __future__ import annotations

import ast
from typing import Optional

from ..infer.exprs import module_docstring
from ..model import CallInfo, ClassInfo, FuncInfo, Special, StubClass
from ..types import (ANY, BOOL, FLOAT, INT, NONE, STR, ClassT, Con, FuncT, InstT, TupleT, Type, Var)
from .attribute_order import Unordered, attribute_order
from .base import EmitterBase
from .cpptypes import slot
from ..abcs import BUILTIN, TESTS, class_abcs
from .literals import string_literal
from .writer import P_AND, P_ASSIGN, P_OR, P_PRIMARY, Ex, join_code


def _is_container(cls: ClassInfo, asked) -> bool:
    """Is a class of the program based on this one of list, dict, OrderedDict and defaultdict?"""
    return cls.container is not None and asked.is_stub and (
        asked.name == cls.container or asked.name == "dict" and cls.container != "list")


class SpecialMixin(EmitterBase):

    def special_value(self, sym: Special, node: ast.expr) -> Ex:
        """A special name that is not called."""
        if sym.name == "__name__":
            name = "__main__" if self.module.is_main else self.module.name
            return Ex(string_literal(name), STR, raw=True)
        if sym.name == "__file__":
            return Ex(string_literal(self.module.path), STR, raw=True)
        if sym.name == "__doc__":
            text = module_docstring(self.module.tree)
            return Ex("py::None", NONE) if text is None else Ex(string_literal(text), STR, raw=True)
        if sym.name == "__debug__":
            return Ex("true", BOOL)
        if sym.name == "print":
            return Ex("[](const auto&... x) { py::print(x...); }", self.ty(node), raw=True,
                      meta='{.name = "print", .whole = py::print_function(), .same = &py::function_mark<"py::print">}')
        raise self.error(f"'{sym.name}' cannot be used here", node)

    def _call_special(self, node: ast.Call, call: CallInfo) -> Ex:
        name = str(getattr(call.target, "name", call.target)).rsplit(".", 1)[-1]
        handler = getattr(self, "_special_" + name, None)
        if handler is None:
            raise self.error(f"'{name}' is not supported here", node)
        return handler(node, call)

    # -- print -------------------------------------------------------------
    def _special_print(self, node: ast.Call, call: CallInfo) -> Ex:
        parts = []
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                parts.append((arg.value, lambda a=arg: Ex(
                    f"py::star({self.iterable(a.value).code})", ANY)))
            elif isinstance(arg, ast.GeneratorExp):
                raise self.error("printing a generator object is not supported", arg)
            else:
                parts.append((arg, lambda a=arg: self.own(a)))
        order = {"sep": 0, "end": 1, "file": 2, "flush": 3}
        options: list[tuple[int, str, ast.expr]] = []
        for keyword in node.keywords:
            if keyword.arg not in order:
                raise self.error("** arguments are not supported for print()", node)
            value = keyword.value
            if isinstance(value, ast.Constant) and value.value in (None, False):
                continue
            options.append((order[keyword.arg], keyword.arg, value))
        options.sort(key=lambda o: o[0])
        fields = []
        values = []
        for _, key, value in options:
            stream = getattr(value, "std_stream", None) if key == "file" else None
            if isinstance(value, ast.Name) and self.gen.program.replaces_streams:
                stream = None                                 # `from sys import stdout`: what it was then
            if stream == "stderr":
                fields.append((".err = ", None))
            elif stream == "stdout":
                continue
            else:
                fields.append((f".{key} = ", len(values)))
                target = {"sep": STR, "end": STR, "file": ANY, "flush": BOOL}[key]
                values.append((value, (lambda v=value: self.truth(v)) if target is BOOL else
                               (lambda v=value, t=target: self.value(v, t))))
        done = self.operands(parts + values, inside=self.gen.effects.inside(node))
        args = [d.code for d in done[:len(parts)]]
        if not fields:
            return Ex(f"py::print({', '.join(args)})", NONE, void=True)
        texts = [name + ("true" if i is None else done[len(parts) + i].code) for name, i in fields]
        # Designated initialisers follow the order of the fields in py::PrintOpts.
        texts.sort(key=lambda t: [".sep", ".end", ".err", ".flush", ".file"].index(t.split(" ")[0]))
        return Ex(f"py::print_to({', '.join([f'{{{', '.join(texts)}}}', *args])})", NONE, void=True)

    def iterable(self, node: ast.expr) -> Ex:
        """``node`` for a C++ template that iterates over it: no string literals."""
        ex = self.own(node)
        return self.types.convert(ex, ex.ty, explicit=ex.raw)

    # -- type tests --------------------------------------------------------
    def _special_isinstance(self, node: ast.Call, call: CallInfo) -> Ex:
        subject_node, spec = node.args
        classes = self._class_list(spec)
        subject = self.expr(subject_node)
        subject = self.types.convert(subject, subject.ty, explicit=subject.raw)
        if (len(classes) > 1 or isinstance(classes[0], ast.expr)) and not isinstance(subject_node, ast.Name):
            subject = self.temp(subject)
        tests = [self.instance_test(subject, c, node) for c in classes]
        if any(t.code == "true" for t in tests):
            return Ex("true", BOOL)
        tests = [t for t in tests if t.code != "false"]
        if not tests:
            return Ex("false", BOOL)
        if len(tests) == 1:
            return tests[0]
        return Ex(" || ".join(dict.fromkeys(t.paren(P_OR + 1) for t in tests)), BOOL, P_OR)

    def _class_list(self, spec: ast.expr) -> list:
        if isinstance(spec, ast.Tuple):
            return [c for e in spec.elts for c in self._class_list(e)]
        if isinstance(spec, ast.BinOp):
            return self._class_list(spec.left) + self._class_list(spec.right)
        if isinstance(spec, ast.Constant) and spec.value is None:
            return [None]
        sym = self._class_named(spec)
        if isinstance(sym, (ClassInfo, StubClass)):
            return [sym]
        if isinstance(sym, Special):
            return [sym]
        return [spec]                       # a variable that holds a class or several

    def instance_test(self, subject: Ex, cls, node: ast.AST) -> Ex:
        """isinstance(subject, cls) as C++."""
        ty = subject.ty
        if isinstance(cls, ast.expr):
            owner = self._type_subject(cls)
            if getattr(owner, "is_self", False) and isinstance(self.ty(owner), InstT):
                return self._instance_of_own_type(subject, owner, node)
            return Ex(f"py::is_instance({subject.code}, {self.value(cls, ANY).code})", BOOL)
        not_none = Ex(f"!py::is_none({subject.code})", BOOL, 15)
        array = isinstance(ty, Con) and ty.cls.elementwise
        if array or ty is ANY and "numpy" in self.gen.program.stub_modules:
            boxed = f"py::Any({subject.code})" if array else subject.code
            if isinstance(cls, StubClass) and cls.elementwise:
                return Ex(f"py::numpy::is_array({boxed})", BOOL)
            if isinstance(cls, StubClass) and cls.module == "builtins" and cls.name == "float":   # np.float64 is one
                return Ex(f"py::numpy::is_python_float({boxed})", BOOL)
        if cls is None:
            return Ex(f"py::is_none({subject.code})", BOOL)
        if isinstance(cls, Special):
            return self._protocol_test(subject, cls, node)
        if not cls.is_stub and cls.is_protocol:
            boxed = self.types.convert(subject, ANY, explicit=True).paren(P_PRIMARY)
            tests = [f'{boxed}.hasattr("{n}")' for n in cls.protocol_members()] or ["true"]
            return Ex(" && ".join(tests), BOOL, P_AND if len(tests) > 1 else P_PRIMARY)
        if cls.is_stub and cls.is_object:
            return Ex("true", BOOL)
        valued = cls.is_stub and cls.module == "builtins" and self.gen.program.has_value_enums(cls.name)
        if valued and (ty is ANY or isinstance(ty, InstT)):   # an IntEnum member is an int as well
            if ty is not ANY and ty.cls.value_kind == cls.name:
                return not_none
            boxed = subject.code if ty is ANY else f"py::Any({subject.code})"
            return Ex(f"py::is_value<{self._boxed_name(cls, node)}>({boxed})", BOOL)
        if ty is ANY:
            return Ex(f"{subject.paren(P_PRIMARY)}.is<{self._boxed_name(cls, node)}>()", BOOL)
        if ty is NONE:
            return Ex("false", BOOL)
        if isinstance(ty, InstT):
            if cls in ty.cls.mro or _is_container(ty.cls, cls):
                return not_none
            return Ex(f"py::Any({subject.code}).is<{self._boxed_name(cls, node)}>()", BOOL)
        names = {INT: ("int",), BOOL: ("bool", "int"), FLOAT: ("float",)}
        if ty in names:
            return Ex("true" if cls.name in names[ty] else "false", BOOL)
        if ty is STR:
            return not_none if cls.name == "str" else Ex("false", BOOL)
        if isinstance(ty, TupleT):
            return Ex("true" if cls.name == "tuple" else "false", BOOL)
        if isinstance(ty, Con):
            if cls in ty.cls.mro:
                return not_none
            if ty.cls in getattr(cls, "mro", ()) or any(
                    ty.cls in c.mro and cls in c.mro for c in self.gen.program.classes):
                return Ex(f"py::Any({subject.code}).is<{self._boxed_name(cls, node)}>()", BOOL)
            if {ty.cls.name, cls.name} == {"OSError", "ValueError"}:    # UnsupportedOperation
                return Ex(f"py::Any({subject.code}).is<{self._boxed_name(cls, node)}>()", BOOL)
        return Ex("false", BOOL)

    def _instance_of_own_type(self, subject: Ex, owner: ast.expr, node: ast.AST) -> Ex:
        """isinstance(subject, type(self)): self may be of any class below this one."""
        cls: ClassInfo = self.ty(owner).cls
        below = cls.all_subclasses()
        if not below:
            return self.instance_test(subject, cls, node)
        tests = []
        for c in [cls, *below]:
            test = self.instance_test(subject, c, node)
            tests.append(f"typeid(*{self.expr(owner).code}.get()) == typeid({self.class_ref(c)}) && "
                         f"{test.paren(P_OR + 2)}")
        return Ex(" || ".join(tests), BOOL, P_OR)

    def _protocol_test(self, subject: Ex, sym: Special, node: ast.AST) -> Ex:
        ty = subject.ty
        if sym.name == "Callable" and isinstance(ty, FuncT):
            return Ex(f"!py::is_none({subject.code})", BOOL, 15)
        if sym.name == "Callable" and ty is ANY:
            return Ex(f"py::callable({subject.code})", BOOL)
        if sym.name in TESTS and sym.full != "typing.Set":
            return self._abc_test(subject, sym.name)
        raise self.error(f"isinstance() with {sym.name} is not supported", node)

    def _abc_test(self, subject: Ex, name: str) -> Ex:
        """isinstance(subject, collections.abc.Mapping) and so on"""
        ty = subject.ty
        asked = Ex(f'py::is_a({subject.code if ty is ANY else f"py::Any({subject.code})"}, "{name}")', BOOL)
        if name == "Hashable" and ty is not ANY and ty not in (INT, FLOAT, BOOL, NONE):
            return asked                                      # None is, too
        not_none = Ex(f"!py::is_none({subject.code})", BOOL, 15)
        if isinstance(ty, InstT):
            answers = {name in class_abcs(c) for c in (ty.cls, *ty.cls.all_subclasses())}
            return asked if len(answers) > 1 else not_none if True in answers else Ex("false", BOOL)
        if ty in (INT, FLOAT, BOOL, NONE) or isinstance(ty, FuncT):
            return Ex(str(name == "Hashable").lower(), BOOL)
        kind = "str" if ty is STR else "tuple" if isinstance(ty, TupleT) else \
            ty.cls.name if isinstance(ty, Con) else ""
        return asked if kind not in BUILTIN else not_none if name in BUILTIN[kind].split() else Ex("false", BOOL)

    def boxed_type(self, cls: StubClass, node: ast.AST) -> Type:
        """The type an instance of a runtime class has inside a py::Any."""
        prims = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}
        if cls.name in prims and cls.module == "builtins":
            return prims[cls.name]
        return Con(cls, tuple(Var(ANY) for _ in cls.type_params))

    def _boxed_name(self, cls, node: ast.AST) -> str:
        if not cls.is_stub:
            return f"py::Ref<{self.class_ref(cls)}>"
        return self.types.cpp(self.boxed_type(cls, node))

    def _special_issubclass(self, node: ast.Call, call: CallInfo) -> Ex:
        sub = self._class_named(node.args[0])
        classes = self._class_list(node.args[1])
        if not all(isinstance(c, (ClassInfo, StubClass)) for c in (sub, *classes)):
            raise self.error("issubclass() needs a class that is known when translating", node)
        kind = "int" if sub.is_stub and sub.name == "bool" else None if sub.is_stub else \
            "tuple" if sub.is_namedtuple else sub.value_kind
        return Ex("true" if any(c in sub.mro or not sub.is_stub and _is_container(sub, c) or c.is_stub and c.module == "builtins"
                                and c.name in (kind, "object") for c in classes) else "false", BOOL)

    def _type_subject(self, node: ast.expr) -> Optional[ast.expr]:
        """x of `type(x)` or `x.__class__`."""
        if isinstance(node, ast.Call) and len(node.args) == 1 \
                and getattr(getattr(node.func, "sym", None), "name", "") == "type":
            return node.args[0]
        if isinstance(node, ast.Attribute) and node.attr == "__class__":
            return node.value
        return None

    def _class_named(self, node: ast.expr) -> object:
        """What a name stands for; `cls` is the class whose copy of the method this is."""
        if getattr(node, "is_self", False) and node.method.kind == "classmethod":
            return self.cls or node.method.cls
        return getattr(node, "sym", None)

    def _type_among(self, left: ast.expr, right: ast.expr) -> Optional[Ex]:
        """type(x) in (int, str)"""
        subject = self._type_subject(left)
        if subject is None or not isinstance(right, (ast.Tuple, ast.List, ast.Set)) or not right.elts \
                or not (isinstance(subject, ast.Name) or getattr(subject, "is_self", False)):
            return None
        tests = [self._type_comparison(ast.Is(), left, item) for item in right.elts]
        return Ex(" || ".join(t.paren(P_OR + 1) for t in tests), BOOL, P_OR if len(tests) > 1 else tests[0].prec)

    def _type_comparison(self, op: ast.cmpop, left: ast.expr, right: ast.expr) -> Optional[Ex]:
        """type(a) is type(b), type(a) == C: classes are compared by name."""
        subjects = [self._type_subject(n) for n in (left, right)]
        if not any(subjects):
            classes = [self._class_named(n) for n in (left, right)]
            if all(isinstance(c, (ClassInfo, StubClass)) for c in classes):
                same = classes[0] is classes[1]
                return Ex("true" if same != isinstance(op, (ast.IsNot, ast.NotEq)) else "false",
                          BOOL)
            return None
        negated = "!" if isinstance(op, (ast.IsNot, ast.NotEq)) else ""
        if all(subjects):
            pair = ", ".join(self.own(s).code for s in subjects)
            return Ex(f"{negated}py::same_type({pair})", BOOL, 15)
        sides = []
        call = "type_name"
        for node, subject in zip((left, right), subjects):
            sym = self._class_named(node)
            if subject is not None:
                sides.append(self.own(subject).code)
            elif isinstance(sym, (ClassInfo, StubClass)):
                same = [c for c in self.gen.program.classes if c.name == sym.name]
                if len(same) + sym.is_stub > 1:
                    if sym.is_stub or sum(c.qualname == sym.qualname for c in same) > 1:
                        raise self.error(f"there are several classes called '{sym.name}'", node)
                    call = "type_qualname"
                sides.append(string_literal(sym.name if call == "type_name" else sym.qualname))
            elif isinstance(self.ty(node), FuncT) or self.ty(node) is ANY:
                other = subjects[0] or subjects[1]
                pair = [self.own(other).code, self.value(node, ANY).code]
                return Ex(f"{negated}py::type_is({', '.join(pair)})", BOOL, 15)
            else:
                raise self.error("types can only be compared with classes or type(x)", node)
        sign = "!=" if isinstance(op, (ast.IsNot, ast.NotEq)) else "=="
        at = 0 if subjects[0] is not None else 1
        sides[at] = f"py::{call}({sides[at]})"
        return Ex(f"{sides[0]} {sign} {sides[1]}", BOOL, 8)

    def _special_type(self, node: ast.Call, call: CallInfo) -> Ex:
        return Ex(f"py::type_of({self.value(node.args[0], ANY).code})", ANY)

    # -- attributes by name ------------------------------------------------
    def _attribute_name(self, node: ast.Call) -> Ex:
        """The name as the string_view the runtime takes."""
        name = self.value(node.args[1], STR)
        if not isinstance(node.args[1], (ast.Constant, ast.Name)):
            name = self.temp(name)                            # the view must not outlive it
        return name if name.raw else Ex(f"{name.paren(P_PRIMARY)}.view()", STR)

    def _special_hasattr(self, node: ast.Call, call: CallInfo) -> Ex:
        cls, constant = self._class_named(node.args[0]), node.args[1]
        if isinstance(cls, ClassInfo) and isinstance(constant, ast.Constant):
            found = cls.lookup(constant.value)
            if found is not None and found[1] in ("method", "property"):
                return Ex("true", BOOL)
        target, name = self.operands([(node.args[0], lambda: self.boxed(node.args[0])),
                                      (node.args[1], lambda: self._attribute_name(node))])
        return Ex(f"{target.paren(P_PRIMARY)}.hasattr({name.code})", BOOL)

    def _special_getattr(self, node: ast.Call, call: CallInfo) -> Ex:
        parts = [(node.args[0], lambda: self.boxed(node.args[0])),
                 (node.args[1], lambda: self._attribute_name(node))]
        if len(node.args) == 2:
            target, name = self.operands(parts)
            return Ex(f"{target.paren(P_PRIMARY)}.getattr({name.code})", ANY)
        parts.append((node.args[2], lambda: self.value(node.args[2], ANY, explicit=True)))
        target, name, default = self.operands(parts)
        if not isinstance(node.args[0], ast.Name):
            target = self.temp(target)
        if not isinstance(node.args[2], (ast.Constant, ast.Name)):
            default = self.temp(default)                      # Python evaluates it in any case
        return Ex(f"{target.code}.hasattr({name.code}) ? {target.code}.getattr({name.code}) : "
                  f"{default.code}", ANY, P_ASSIGN)

    def _special_setattr(self, node: ast.Call, call: CallInfo) -> Ex:
        target, name, value = self.operands([
            (node.args[0], lambda: self.boxed(node.args[0])),
            (node.args[1], lambda: self._attribute_name(node)),
            (node.args[2], lambda: self.value(node.args[2], ANY))])
        return Ex(f"{target.paren(P_PRIMARY)}.setattr({name.code}, {value.code})", NONE, void=True)

    def _special_vars(self, node: ast.Call, call: CallInfo) -> Ex:
        """vars(x) and x.__dict__: a new dictionary, or a view for the loop around it."""
        source = node.args[0]
        cls = self.user_class(self.ty(source))
        for c in [cls, *cls.all_subclasses()] if cls is not None else []:
            try:
                attribute_order(self.gen.program, c)
            except Unordered as reason:
                shown = "__dict__" if getattr(node, "attribute", False) else "vars()"
                raise self.error(f"{shown} is not supported here: {reason}", node) from None
        name = "live_vars" if node.live else "vars"
        flag = ", true" if getattr(node, "attribute", False) and cls is None else ""
        return Ex(f"py::{name}({self.own(source).code}{flag})", self.ty(node))

    def _special_typing_cast(self, node: ast.Call, call: CallInfo) -> Ex:
        return self.value(node.args[1], self.ty(node), explicit=True)

    def _special_callable(self, node: ast.Call, call: CallInfo) -> Ex:
        ex = self.expr(node.args[0])
        if isinstance(ex.ty, FuncT):
            return Ex("true" if ex.raw else f"!py::is_none({ex.code})", BOOL, 15)
        if isinstance(self.ty(node.args[0]), ClassT):
            return Ex("true", BOOL)
        return Ex(f"py::callable({ex.code})", BOOL)

    def _special_super(self, node: ast.Call, call: CallInfo) -> Ex:
        raise self.error("super() can only be used to call a method", node)

    # -- constructors and iterators stubs cannot express -------------------
    def _special_dict(self, node: ast.Call, call: CallInfo) -> Ex:
        """dict(a=1, b=2), dict(other, a=1)"""
        ty = self.ty(node)
        if not isinstance(ty, Con):
            raise self.error("this call of dict() is not supported", node)
        key_ty, value_ty = ty.args[:2]
        name = self.types.cpp(ty)
        if not node.args and all(k.arg is not None for k in node.keywords):
            done = self.operands([(k.value, lambda k=k: self.item(k.value, value_ty))
                                  for k in node.keywords], ordered=True, lent=True)
            pairs = [f'{{"{k.arg}", {v.code}}}' for k, v in zip(node.keywords, done)]
            return Ex(f"{name}{{{', '.join(pairs)}}}" if pairs else f"{name}::make()", ty)
        out = self.names.fresh("items")
        with self.capture() as buffer:
            start = self.own(node.args[0]).code if node.args else ""
            self.out.line(f"auto {out} = {name}::make({start});")
            for keyword in node.keywords:
                if keyword.arg is None:
                    self.out.line(f"{out}.update({self.own(keyword.value).code});")
                else:
                    key = self.types.convert(Ex(string_literal(keyword.arg), STR, raw=True), key_ty)
                    self.out.line(f"{out}.set({key.code}, "
                                  f"{self.value(keyword.value, value_ty).code});")
        self._no_yield(node)
        return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ty)

    def _plain_runtime_call(self, name: str, node: ast.Call) -> Ex:
        if len(node.args) == 1 and isinstance(node.args[0], ast.Starred) and not node.keywords:
            star = node.args[0].value
            return Ex(f"py::{name}_star({self.own(star).code})", self.ty(node))
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            raise self.error(f"this call of {name}() is not supported", node)
        args = self.operands([(a, lambda a=a: self.own(a)) for a in node.args])
        return Ex(f"py::{name}({', '.join(a.code for a in args)})", self.ty(node))

    def _special_zip_star(self, node: ast.Call, call: CallInfo) -> Ex:
        return Ex(f"py::zip_star({self.own(call.args[0].expr).code})", self.ty(node))

    def _special_zip(self, node: ast.Call, call: CallInfo) -> Ex:
        return self._plain_runtime_call("zip", node)

    def _special_map(self, node: ast.Call, call: CallInfo) -> Ex:
        return self._plain_runtime_call("map", node)

    def _special_exit(self, node: ast.Call, call: CallInfo) -> Ex:
        code = self.value(node.args[0], ANY).code if node.args else ""
        return Ex(f"py::raise(py::make<py::SystemExit>({code}))", NONE, void=True)

    _special_quit = _special_exit

    # -- typing and caches --------------------------------------------------
    def _special_cast(self, node: ast.Call, call: CallInfo) -> Ex:
        return self.value(node.args[1], self.ty(node))

    def _special_cache_clear(self, node: ast.Call, call: CallInfo) -> Ex:
        return Ex(f"{self._cache_of(node)}.cache_clear()", NONE, void=True)

    def _special_cache_info(self, node: ast.Call, call: CallInfo) -> Ex:
        return Ex(f"{self._cache_of(node)}.cache_info()", self.ty(node))

    def _cache_of(self, node: ast.Call) -> str:
        func = getattr(node.func.value, "sym", None)
        if isinstance(func, FuncInfo) and func.parent is not None:
            return f"(*{self.cache_name(func)})"
        if not isinstance(func, FuncInfo) or func.kind != "function":
            raise self.error("only the cache of a plain function can be used", node)
        return self.global_name(func.module, self.cache_name(func))

    # -- dataclasses and namedtuples ---------------------------------------
    def _record(self, node: ast.Call, call: CallInfo) -> tuple[ClassInfo, Ex]:
        """The dataclass or namedtuple instance a helper works on."""
        source = call.recv
        cls = self.user_class(self.ty(source))
        if cls is None:
            raise self.error("this needs a dataclass that is known when translating", node)
        if self.is_self(source):
            return cls, Ex("this", InstT(cls))
        simple = isinstance(source, ast.Name)
        return cls, self.expr(source) if simple else self.temp(self.own(source))

    def _fields_of(self, cls: ClassInfo, record: Ex, fields: Optional[list] = None) -> list[Ex]:
        return [Ex(f"{record.code}->{p.info.cpp_name}", slot(p.info.var))
                for p in fields or cls.dataclass_fields]

    def _special_dataclass_replace(self, node: ast.Call, call: CallInfo) -> Ex:
        """dataclasses.replace(obj, x=1) and point._replace(x=1)"""
        given = {a.param.name: a.expr for a in call.args}
        cls = self.user_class(self.ty(call.recv))
        if cls is not None and cls.is_dataclass and cls.all_subclasses():
            for c in cls.all_subclasses():
                if "__init__" in c.methods or not c.is_dataclass:
                    raise self.error(f"replace() is not supported here: the object may be a '{c.name}', "
                                     "which is not a plain dataclass", node)
            target, *values = self.operands(
                [(call.recv, lambda: self.boxed(call.recv))]
                + [(e, lambda e=e: self.value(e, ANY)) for e in given.values()])
            named = ", ".join(f'{{"{name}", {v.code}}}' for name, v in zip(given, values))
            return self.types.convert(Ex(f'{target.paren(P_PRIMARY)}.call_method_args("__replace__", '
                                         f"py::Args{{{{}}, {{{named}}}}})", ANY), InstT(cls))
        cls, record = self._record(node, call)
        parts = []
        for param, old in zip(cls.dataclass_fields, self._fields_of(cls, record)):
            if not param.init:
                continue
            value = given.get(param.name)
            parts.append((value, lambda v=value, p=param, o=old: o if v is None
                          else self.value(v, p.info.var)))
        args = self.operands(parts)
        return Ex(f"py::make<{self.class_ref(cls)}>({', '.join(a.code for a in args)})", InstT(cls))

    _special_namedtuple_replace = _special_dataclass_replace

    def _special_dataclass_replace_by_name(self, node: ast.Call, call: CallInfo) -> Ex:
        """replace(x, **changes), or with an x whose class only the running program knows"""
        target = self.boxed(call.recv)
        named = ast.copy_location(ast.Call(node.func, [], node.keywords), node)
        copy = Ex(f"{self.support('replaced')}({target.code}, {self.args_object(named).code})", ANY)
        return self.types.convert(copy, self.ty(node))

    def _special_namedtuple_asdict(self, node: ast.Call, call: CallInfo) -> Ex:
        ty = self.ty(node)
        name = self.types.cpp(ty)
        if self.ty(call.recv) is ANY:
            found = Ex(f"{self.support('record_dict')}({self.boxed(call.recv).code})", ANY)
            return self.types.convert(found, ty)
        cls = self.user_class(self.ty(call.recv))
        if "dataclass" in str(call.target) and cls is not None and cls.subclasses_add_fields():
            return self.types.convert(Ex(f'{self.boxed(call.recv).paren(P_PRIMARY)}.getattr("__asdict__")', ANY), ty)
        cls, record = self._record(node, call)
        if "dataclass" in str(call.target):
            return Ex(self.record_dict(cls, record, name, slot(ty.args[1])), ty)
        pairs = [f'{{"{p.name}", {self.types.convert(f, ty.args[1]).code}}}'
                 for p, f in zip(cls.dataclass_fields, self._fields_of(cls, record))]
        return Ex(f"{name}{{{', '.join(pairs)}}}", ty)

    def record_dict(self, cls: ClassInfo, record: Ex, name: str, value_ty: Type) -> str:
        """asdict(record): nested dataclasses become dicts, containers are copied."""
        pairs = []
        for param, field in zip(cls.stored_fields, self._fields_of(cls, record, cls.stored_fields)):
            if field.ty not in (INT, FLOAT, BOOL, STR):
                field = Ex(f"{self.support('as_plain')}({field.code})", ANY)
            pairs.append(f'{{"{param.name}", {self.types.convert(field, value_ty).code}}}')
        return f"{name}{{{', '.join(pairs)}}}" if pairs else f"{name}::make()"

    _special_dataclass_asdict = _special_namedtuple_asdict

    def has_relatives(self, cls: ClassInfo) -> bool:
        """Is a dataclass above or below this one?  Then an object may be of another class."""
        return bool(cls.all_subclasses()) or any(c is not cls and not c.is_stub and c.is_dataclass for c in cls.mro)

    def field_list(self, cls: ClassInfo) -> str:
        """fields(cls)"""
        items = []
        for p in cls.stored_fields:
            tree = p.module.tree                              # its annotations: text or classes?
            text = any(isinstance(s, ast.ImportFrom) and s.module == "__future__"
                       and any(a.name == "annotations" for a in s.names) for s in tree.body)
            kind = string_literal(ast.unparse(p.annotation)) if text else "py::None"
            flags = ", ".join(str(bool(f)).lower() for f in (p.init, p.repr, p.compare, p.kind == "kwonly"))
            items.append(f"py::make<py::dataclasses::Field>({string_literal(p.name)}, {kind}, {flags})")
        return f"py::VTuple<py::Ref<py::dataclasses::Field>>{{{', '.join(items)}}}"

    def _special_dataclass_fields(self, node: ast.Call, call: CallInfo) -> Ex:
        ty = self.ty(call.recv)
        if not isinstance(ty, InstT):
            return Ex(self.field_list(self._class_named(call.recv)), self.ty(node))
        if ty.cls.subclasses_add_fields():
            return self.types.convert(Ex(f'{self.boxed(call.recv).paren(P_PRIMARY)}.getattr("__fields__")', ANY),
                                      self.ty(node))
        if not isinstance(call.recv, ast.Name):
            self.temp(self.own(call.recv))
        return Ex(self.field_list(ty.cls), self.ty(node))

    def _special_dataclass_fields_of(self, node: ast.Call, call: CallInfo) -> Ex:
        """fields(x) with x of any class"""
        return self.types.convert(Ex(f"py::dataclasses::fields_of({self.boxed(call.recv).code})", ANY), self.ty(node))

    def _special_dataclass_is(self, node: ast.Call, call: CallInfo) -> Ex:
        ty = self.ty(call.recv)
        cls = ty.cls if isinstance(ty, (InstT, ClassT)) else None
        if ty is ANY or isinstance(ty, InstT) and ty.cls.all_subclasses():
            return Ex(f"py::dataclasses::is_dataclass({self.boxed(call.recv).code})", BOOL)
        if not isinstance(ty, ClassT) and not isinstance(call.recv, ast.Name):
            self.temp(self.own(call.recv))
        return Ex(str(any(getattr(c, "is_dataclass", False) for c in getattr(cls, "mro", ()))).lower(), BOOL)

    def _holds_records(self, ty: Type) -> bool:
        """asdict() and astuple() would convert values inside this one."""
        cls = self.user_class(ty)
        if cls is not None:
            return cls.is_dataclass or cls.is_namedtuple
        parts = ty.args if isinstance(ty, Con) else ty.elems if isinstance(ty, TupleT) else ()
        return ty is ANY or any(self._holds_records(slot(p)) for p in parts)

    def _special_dataclass_astuple(self, node: ast.Call, call: CallInfo) -> Ex:
        cls, record = self._record(node, call)
        fields = self._fields_of(cls, record, cls.stored_fields)
        if cls.subclasses_add_fields():
            raise self.error(f"astuple() of a '{cls.name}' is not supported: its subclasses have more fields", node)
        if any(self._holds_records(f.ty) for f in fields):
            raise self.error("astuple() with nested dataclasses is not supported", node)
        return Ex(f"{self.types.cpp(self.ty(node))}{{{', '.join(f.code for f in fields)}}}",
                  self.ty(node))

    def _special_namedtuple_make(self, node: ast.Call, call: CallInfo) -> Ex:
        """Point._make(iterable)"""
        cls = self.ty(node).cls
        items = self.expr(node.args[0])
        items = self.types.convert(items, items.ty, explicit=items.raw)
        count = len(cls.dataclass_fields)
        source = self.temp(Ex(f"py::unpack<{count}>({items.code})", ANY))
        elem = self.element_of(items.ty, node)
        args = [self.types.convert(Ex(f"py::get<{i}>({source.code})", slot(elem)), p.info.var).code
                for i, p in enumerate(cls.dataclass_fields)]
        return Ex(f"py::make<{self.class_ref(cls)}>({', '.join(args)})", InstT(cls))


__all__ = ["SpecialMixin"]
