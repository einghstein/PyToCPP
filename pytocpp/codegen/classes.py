"""User classes: declarations, members, constructors and class statements."""
from __future__ import annotations

import ast
from typing import Optional

from ..model import ClassInfo, FuncInfo, ParamInfo, StubClass, VarInfo
from ..types import ANY, INT, NONE, STR, type_of
from .attribute_order import Unordered, attribute_order
from .base import EmitterBase
from .bridges import OWN_ATTRIBUTES, OWN_STR, Bridge
from .comments import docstring_lines
from .cpptypes import needs_init, slot
from .literals import constant
from .exprs import const_int
from .functions import wrap_signature
from .writer import Ex, Writer


def literal_default(node: Optional[ast.expr]) -> Optional[Ex]:
    """The C++ literal for a constant initial value."""
    if isinstance(node, ast.Constant):
        return constant(node.value, getattr(node, "ty", None))
    value = const_int(node)
    return constant(value) if value is not None else None


class ClassMixin(EmitterBase):

    # -- declaration -------------------------------------------------------
    def class_declaration(self, cls: ClassInfo, out: Writer) -> None:
        comments = self.gen.comments[cls.module]
        self._check_roots(cls)
        if cls.find_method("__getattr__") is not None:        # reading an attribute that is not there yet calls it
            try:
                attribute_order(self.gen.program, cls)
            except Unordered as reason:
                raise self.error(f"__getattr__ is supported only if __init__ sets every attribute of the class: {reason}",
                                 cls.node) from None
        for text in docstring_lines(cls.node):
            out.line(text)
        bases = [b for b in cls.bases if not (b.is_stub and b.is_object)]
        how = "public virtual" if cls.virtual_bases else "public"
        names = self._enum_base(cls) if cls.is_enum else [self.class_ref(b) for b in bases] \
            or ["py::Object"]
        header = f"class {cls.cpp_name} : {', '.join(f'{how} {n}' for n in names)}"
        note = comments.on(cls.node.lineno, cls.node.lineno)
        out.line(f"{header} {{" + (f"  {note}" if note else ""))
        out.line("public:")
        with out.indent():
            start = len(out.lines)
            self._data_members(cls, out)
            if len(out.lines) > start:
                out.blank()
            before = len(out.lines)
            self._constructor_declarations(cls, out)
            for func in self.class_functions(cls):
                self._declare_method(cls, func, out)
            self._mro_forwarders(cls, out)
            self._chosen_init(cls, out)
            self._super_declarations(cls, out)
            if len(out.lines) > before:
                out.blank()
            for bridge in self.bridges(cls):
                head = f"{'static ' if bridge.static else ''}{bridge.ret} {bridge.name}({bridge.params})" \
                       f"{' override' if bridge.override else ''}"
                out.line(f"{head} {{ {bridge.body[0]} }}" if bridge.inline else f"{head};")
        out.line("};")

    def _check_roots(self, cls: ClassInfo) -> None:
        """What a class with several bases may inherit from the runtime."""
        if not cls.several_bases:
            return
        stubs = cls.stub_bases()
        others = [b for b in stubs if not b.is_exception and b.name not in ("Thread", "Timer", "_StrClass")]
        roots = {(b.is_exception, b.name in ("Thread", "Timer"), b.name == "_StrClass") for b in stubs}
        if others or len(roots) > 1:
            raise self.error(f"class '{cls.name}' inherits from several runtime classes "
                             f"({', '.join(b.name for b in cls.stub_bases())}), which is not "
                             "supported", cls.node)
        layouts = [b for b in stubs if b.name in OWN_ATTRIBUTES]
        if len(layouts) > 1:
            raise self.error("multiple bases have instance lay-out conflict "
                             f"({' and '.join(b.name for b in layouts)})", cls.node)
        for base in cls.mro[1:]:
            if not base.is_stub:
                self._check_mixin(cls, base, stubs)

    def _check_mixin(self, cls: ClassInfo, base: ClassInfo, stubs: list[StubClass]) -> None:
        """``base`` was written for another runtime class than ``cls`` has: its super() calls
        lead there."""
        after = [b for b in stubs if b not in base.mro and cls.mro.index(b) > cls.mro.index(base)]
        if any(b.name in ("Thread", "Timer") for b in after) and "run" in base.methods \
                and cls.find_method("run") is base.methods["run"]:
            raise self.error(f"the run() of this thread comes from '{base.name}', which is no "
                             "Thread itself", cls.node, f"define run() in class {cls.name}")
        for name, special in (("__init__", OWN_ATTRIBUTES), ("__str__", OWN_STR), ("run", ())):
            func = base.methods.get(name)
            changed = [b for b in after if b.name in special or not b.is_exception]
            if func is None or not changed:
                continue
            for node in ast.walk(func.node):
                call = getattr(node, "call", None)
                if call is None or call.kind != "super_stub" or node.func.attr != name:
                    continue
                if name != "__init__" or changed[0].name in ("StopIteration", "SystemExit") \
                        or len(node.args) > 1 or any(isinstance(a, ast.Starred) for a in node.args):
                    raise self.error(f"super().{name}() in class '{base.name}' reaches "
                                     f"{changed[0].name}.{name}() when it is part of class "
                                     f"'{cls.name}', which is not supported", node,
                                     f"call {changed[0].name}.{name}(self, ...) in class {cls.name}")

    def _enum_base(self, cls: ClassInfo) -> list[str]:
        """The C++ base of an enum class; see the top of enum.hpp."""
        users = [b for b in cls.bases if not b.is_stub]
        if users:
            base = self.class_ref(users[0])
        else:
            base = self.class_ref(next(b for b in cls.bases if not b.is_object))
        if len(cls.bases) > 1:
            raise self.error("enum classes with several bases are not supported", cls.node)
        if not cls.enum_members:
            return [base]
        for stub, kind in (("_IntMixinEnum", INT), ("_StrMixinEnum", STR)):
            if any(c.is_stub and c.name == stub for c in cls.mro) and cls.enum_value.type is not kind:
                raise self.error(f"the values in class {cls.name}({kind.name}, Enum) must all be of "
                                 f"type {kind.name}", cls.node)
        args = [cls.cpp_name, self.types.slot(cls.enum_value), *([base] if base != "py::Enum" else [])]
        return [f"py::EnumOf<{', '.join(args)}>"]

    def _data_members(self, cls: ClassInfo, out: Writer) -> None:
        if "pickle" in self.gen.program.stub_modules:
            add = "add_tuple" if cls.is_namedtuple else "add"
            out.line(f"inline static const bool py_pickles = py::pickle::{add}<{cls.cpp_name}>();")
            if {"append", "extend", "__setitem__"} & set(cls.methods) and not (cls.name.startswith("_") and "_contents" in cls.fields):
                out.line("static constexpr bool py_fills_itself = true;")
        comments = self.gen.comments[cls.module]
        notes: dict[str, tuple[list[str], Optional[str]]] = {}
        last = cls.node.lineno
        for stmt in cls.node.body:
            target = getattr(stmt, "target", None) or (getattr(stmt, "targets", None) or [None])[0]
            if isinstance(target, ast.Name):
                notes[target.id] = (comments.before(last + 1, stmt.lineno - 1),
                                    comments.on(stmt.lineno, stmt.end_lineno or stmt.lineno))
            last = stmt.end_lineno or last
        for name, info in cls.class_attrs.items():
            above, note = notes.pop(name, ([], None))
            for text in above:
                out.line(text)
            if getattr(info, "is_enum_member", False):
                out.line(f"inline static py::Ref<{cls.cpp_name}> {info.cpp_name};"
                         + (f"  {note}" if note else ""))
                continue
            literal = literal_default(info.default)
            ty = self.types.slot(info.var)
            if info.follows is not None:
                start = f"{{&{self.class_ref(info.follows.owner)}::{info.follows.cpp_name}}}"
                out.line(f"inline static py::Inherited<{ty}> {info.cpp_name}{start};")
                continue
            start = needs_init(slot(info.var))
            if literal is not None and literal.code != "py::None":
                start = f" = {self.types.convert(literal, info.var).code}"
            out.line(f"inline static {ty} {info.cpp_name}{start};" + (f"  {note}" if note else ""))
        for name, info in cls.fields.items():
            above, note = notes.pop(name, ([], None))
            for text in above:
                out.line(text)
            start = needs_init(slot(info.var))
            if info.inherits:
                out.line(f"py::Inherited<{self.types.slot(info.var)}> {info.cpp_name}"
                         f"{{&{info.init_from_classattr.cpp_name}}};" + (f"  {note}" if note else ""))
                continue
            if info.init_from_classattr is not None:
                source = info.init_from_classattr
                literal = literal_default(source.default)
                start = f" = {source.cpp_name}"
                if literal is not None and source.assign_count <= 1:
                    start = "" if literal.code == "py::None" else \
                        f" = {self.types.convert(literal, info.var).code}"
            if name == "_contents" and getattr(cls.node, "container", None):
                start = f" = {self.types.slot(info.var)}::make()"
            out.line(f"{self.types.slot(info.var)} {info.cpp_name}{start};"
                     + (f"  {note}" if note else ""))
        if cls in self.gen.program.listed_classes and (cls.several_bases or all(b.is_stub for b in cls.bases)):
            out.line("bool py_finished = false;  // __init__ has set every attribute that vars() lists")
        for prop in cls.properties.values():
            if prop.cached:
                out.line(f"std::optional<{self.types.slot(prop.getter.ret)}> "
                         f"{prop.getter.cpp_name}_cache;")
        self._attribute_accessors(cls, out)
        for func in self.class_functions(cls):
            for param in func.params:
                if param.static_default and func.cloned_from is None:
                    out.line(f"inline static {self.types.slot(param.info.var)} "
                             f"{self.static_default_name(func, param)};")
            if func.cache:
                out.line(f"inline static {self.declare_memo(func)}")
        for param in getattr(cls, "own_params", []):
            if param.static_default:
                out.line(f"inline static {self.types.slot(param.info.var)} "
                         f"{param.info.cpp_name}_default;")
            elif self.needs_factory(param):
                out.line(f"static {self.types.slot(param.info.var)} "
                         f"{param.info.cpp_name}_factory();")

    def _attribute_accessors(self, cls: ClassInfo, out: Writer) -> None:
        """self.NAME, when subclasses give NAME another value."""
        for name, info in cls.class_attrs.items():
            bases = [b.class_attrs[name] for b in cls.mro[1:]
                     if not b.is_stub and name in b.class_attrs]
            if name in self.gen.program.class_stores and not cls.is_enum:
                self._class_setter(cls, info, out)
            if not bases and not info.overridden or name in self._field_names(cls) \
                    and name not in self.gen.program.class_reads:
                continue
            ty = self.types.slot(info.var)
            if any(self.types.slot(b.var) != ty for b in bases):
                raise self.error(f"class attribute '{name}' has another type in a base class",
                                 info.node or cls.node)
            head, tail = ("", " override") if bases else ("virtual ", "")
            out.line(f"{head}{ty} {info.cpp_name}_value(){tail} {{ return {self.shown(info)}; }}")

        if sum(not b.is_stub for b in cls.bases) < 2:
            return
        for name in dict.fromkeys(n for c in cls.mro[1:] if not c.is_stub for n in c.class_attrs):
            found = [c.class_attrs[name] for c in cls.mro[1:]         # C++ needs the choice made
                     if not c.is_stub and name in c.class_attrs]
            if len(found) > 1 and name not in cls.class_attrs | cls.fields \
                    and (name not in self._field_names(cls)
                         or name in self.gen.program.class_reads):
                value = self.var_name(found[0]) + (".get()" if found[0].inherits else "")
                out.line(f"{self.types.slot(found[0].var)} {found[0].cpp_name}_value() override "
                         f"{{ return {value}; }}")

    def _class_setter(self, cls: ClassInfo, info: VarInfo, out: Writer) -> None:
        """What `type(x).NAME = value` calls."""
        users = self.gen.program.class_stores[info.name]
        if cls in users:
            head, tail = ("", " override") if any(c in users for c in cls.mro[1:]) \
                else ("virtual ", "")
            out.line(f"{head}void {info.cpp_name}_set({self.types.slot(info.var)} value){tail} "
                     f"{{ {'this->' if info.cpp_name == 'value' else ''}{info.cpp_name} = std::move(value); }}")

    @staticmethod
    def _field_names(cls: ClassInfo) -> set[str]:
        return {n for c in cls.mro if not c.is_stub for n in c.fields}

    def class_functions(self, cls: ClassInfo) -> list[FuncInfo]:
        """Methods and property functions in source order."""
        found = [*cls.methods.values()]
        for prop in cls.properties.values():
            found += [f for f in (prop.getter, prop.setter) if f is not None and f.cls is cls]
        return sorted(dict.fromkeys(found), key=lambda f: (getattr(f.node, "lineno", 0), f.name))

    def _declare_method(self, cls: ClassInfo, func: FuncInfo, out: Writer) -> None:
        static = func.kind in ("staticmethod", "classmethod")
        mark = "static " if static else ""
        tail = ";"
        if not static and func.name not in ("__init__", "__post_init__"):
            if self._really_overrides(func):
                tail = " override;"
            elif self._really_overridden(cls, func):
                mark = "virtual "
            if self.is_pure_virtual(cls, func):
                mark = "" if tail == " override;" else "virtual "
                tail = tail[:-1] + " = 0;"
        out.line(wrap_signature(f"{mark}{self.return_type(func)} {func.cpp_name}",
                                self.declaration_params(func), tail))

    def _shape(self, func: FuncInfo) -> tuple:
        return (func.cpp_name, self.return_type(func),
                tuple(self.types.slot(p.info.var) for p in func.params))

    def _really_overrides(self, func: FuncInfo) -> bool:
        """Does C++ see an override of a base method we declared virtual?"""
        base = func.overrides
        while base is not None:
            if base.kind not in ("staticmethod", "classmethod") \
                    and self._shape(base) == self._shape(func):
                return True
            base = base.overrides
        return False

    def _really_overridden(self, cls: ClassInfo, func: FuncInfo) -> bool:
        def functions(sub: ClassInfo):
            return self.class_functions(sub)
        return any(f.name == func.name and f.kind == func.kind and self._shape(f) == self._shape(func)
                   for sub in cls.all_subclasses() for f in functions(sub))

    def is_pure_virtual(self, cls: ClassInfo, func: FuncInfo) -> bool:
        return func.is_abstract and cls.is_abstract and not self._has_real_body(func) \
            and func.name != "__init__" and all(              # one with more parameters is no C++ override
                self._shape(f) == self._shape(func) for sub in cls.all_subclasses()
                for f in self.class_functions(sub) if f.name == func.name and f.kind == func.kind)

    @staticmethod
    def _has_real_body(func: FuncInfo) -> bool:
        return any(not isinstance(s, (ast.Pass, ast.Raise)) and not (
            isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)) for s in func.body)

    def missing_methods(self, cls: ClassInfo) -> list[str]:
        """Abstract methods without implementation: the class cannot be created."""
        if not cls.is_abstract:
            return []
        names: list[str] = []
        for base in cls.mro:
            if base.is_stub:
                continue
            for name in [*base.methods, *base.properties]:
                _, kind, info = cls.lookup(name)
                func = info.getter if kind == "property" else info
                if isinstance(func, FuncInfo) and func.is_abstract and name not in names:
                    names.append(name)
        return sorted(names)

    # -- constructors ------------------------------------------------------
    def _generated_init(self, cls: ClassInfo) -> bool:
        return "__init__" not in cls.methods and (
            cls.is_namedtuple or cls.is_dataclass and cls.dataclass_opts.get("init", True))

    def _preset_fields(self, cls: ClassInfo) -> list[tuple[VarInfo, VarInfo]]:
        """(field, class attribute): class attributes that change the first value of an
        inherited field."""
        attrs = dict(cls.class_attrs)
        if sum(not b.is_stub for b in cls.bases) > 1:         # the first in the MRO decides
            for base in cls.mro[1:]:
                for name, info in ({} if base.is_stub else base.class_attrs).items():
                    attrs.setdefault(name, info)
        return [(base.fields[name], info) for name, info in attrs.items()
                for base in cls.mro[1:] if not base.is_stub and name in base.fields]

    def _constructor_declarations(self, cls: ClassInfo, out: Writer) -> None:
        if self._preset_fields(cls):
            out.line(f"{cls.cpp_name}();")
        if self._generated_init(cls):
            out.line(wrap_signature("void __init__", self._init_params(cls, True), ";"))
        if cls.is_namedtuple and "__iter__" not in cls.methods:
            types = ", ".join(self.types.slot(p.info.var) for p in cls.dataclass_fields)
            names = ", ".join(p.info.cpp_name for p in cls.dataclass_fields)
            out.line(f"py::Tuple<{types}> __iter__() const {{ return {{{names}}}; }}")

    def _init_params(self, cls: ClassInfo, defaults: bool) -> list[str]:
        params = [p for p in cls.dataclass_fields if p.init]
        out: list[str] = []
        open_end = True
        for param in reversed(params):
            open_end = open_end and param.default is not None
            tail = f" = {self._field_default(param)}" if defaults and open_end else ""
            out.insert(0, f"{self.types.slot(param.info.var)} {param.info.cpp_name}{tail}")
        return out

    def _field_default(self, param: ParamInfo) -> str:
        """A dataclass default; factories run on every call, as C++ defaults do."""
        if param.static_default:
            owner = param.info.owner
            name = f"{param.info.cpp_name}_default"
            return name if owner is self.cls else f"{self.class_ref(owner)}::{name}"
        if self.needs_factory(param):
            owner = param.info.owner
            name = f"{param.info.cpp_name}_factory()"
            return name if owner is self.cls else f"{self.class_ref(owner)}::{name}"
        with self.capture() as buffer:
            ex = self.value(param.default, param.info.var)
        if buffer.lines or "\n" in ex.code:
            raise self.error(f"the default of '{param.name}' is too complex", param.default,
                             "move it into a function")
        return ex.code.replace("[&]", "[]")

    def class_definitions(self, cls: ClassInfo, out: Writer) -> None:
        """Out-of-line member functions."""
        name = cls.cpp_name
        presets = self._preset_fields(cls)
        if presets:
            with out.block(f"{name}::{name}()"):
                for field, info in presets:
                    source = info.cpp_name if info.owner is cls else self.var_name(info)
                    out.line(f"{field.cpp_name}.follow(&{source});" if field.inherits
                             else f"{field.cpp_name} = {source};")
            out.blank()
        for param in getattr(cls, "own_params", []):
            if self.needs_factory(param):
                with self.capture() as buffer:
                    ex = self.value(param.default, param.info.var)
                self._write(out, f"{self.types.slot(param.info.var)} "
                                 f"{name}::{param.info.cpp_name}_factory() {{",
                            [*buffer.lines, f"return {ex.code};"])
                out.blank()
        if self._generated_init(cls):
            lines = []
            for param in cls.dataclass_fields:
                field = param.info.cpp_name
                if param.init:
                    lines.append(f"this->{field} = {field};")
                elif param.default is not None:
                    lines.append(f"{field} = {self._field_default(param)};")
            if cls.find_method("__post_init__") is not None:
                lines.append("__post_init__();")
            self._write(out, wrap_signature(f"void {name}::__init__",
                                            self._init_params(cls, False), " {"), lines)
            out.blank()
        comments = self.gen.comments[cls.module]
        last = cls.node.lineno
        for func in self.class_functions(cls):
            node = func.node
            first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
            above = comments.before(last + 1, first - 1) if func.cloned_from is None else []
            last = max(last, node.end_lineno or 0)
            if self.is_pure_virtual(cls, func):
                continue
            for text in [*above, *docstring_lines(node)]:
                out.line(text)
            emitter = self.member_emitter(cls, func)
            cached = next((p for p in cls.properties.values() if p.getter is func and p.cached), None)
            if cached is not None:
                emitter.cached_property(func, out, f"{name}::")
            else:
                emitter.definition(func, out, f"{name}::", defaults=False)
            out.blank()
        self._super_definitions(cls, out)
        for bridge in self.bridges(cls):
            if not bridge.inline:
                self._write(out, wrap_signature(f"{bridge.ret} {name}::{bridge.name}",
                                                [bridge.params] if bridge.params else [], " {"),
                            bridge.body)
                out.blank()

    def member_emitter(self, cls: ClassInfo, func: Optional[FuncInfo]):
        """An emitter whose code runs inside a member function of ``cls``."""
        new = type(self)(self.gen, self.module, func, cls, self.gen.names())
        return new

    def cached_property(self, func: FuncInfo, out: Writer, owner: str) -> None:
        cache = f"{func.cpp_name}_cache"
        lines = self.function_body(func)
        ret = self.return_type(func)
        with out.block(f"{ret} {owner}{func.cpp_name}()"):
            out.line(f"if (!{cache}) {{")
            out.line(f"    {cache} = [&]() -> {ret} {{")
            with out.indent(), out.indent():
                out.extend(lines)
            out.line("    }();")
            out.line("}")
            out.line(f"return *{cache};")

    # -- multiple inheritance ----------------------------------------------
    def _mro_forwarders(self, cls: ClassInfo, out: Writer) -> None:
        """Members that several bases define: C++ calls them ambiguous, Python takes the
        first in the MRO.  A forwarding member makes the same choice."""
        users = [b for b in cls.bases if not b.is_stub]
        if len(users) < 2:
            return
        if "__init__" not in cls.methods and not self._generated_init(cls):
            made = {next((c for c in b.mro if not c.is_stub and (
                "__init__" in c.methods or self._generated_init(c))), None) for b in users} - {None}
            if len(made) > 1 and any(self._generated_init(c) for c in made):
                raise self.error(f"'{cls.name}' inherits several constructors, one of them "
                                 "generated by @dataclass", cls.node, "give it its own __init__")
        own = {f.cpp_name for f in self.class_functions(cls)}
        found: dict[str, list[FuncInfo]] = {}
        for base in cls.mro[1:]:
            for func in [] if base.is_stub else self.class_functions(base):
                found.setdefault(func.cpp_name, []).append(func)
        for name, funcs in found.items():
            seen = {next((f for c in b.mro for f in funcs if f.cls is c), None) for b in users}
            if name in own or len(seen - {None}) < 2:
                continue
            func = funcs[0]                                 # the MRO's choice
            static = func.kind in ("staticmethod", "classmethod")
            virtual = not static and name != "__init__" and any(
                self._shape(f) == self._shape(func) and (
                    self._really_overrides(f) or self._really_overridden(f.cls, f)) for f in funcs)
            ret = self.return_type(func)
            args = ", ".join(p.info.cpp_name for p in func.params)
            code = f"{'' if ret == 'void' else 'return '}{self.class_ref(func.cls)}::{name}({args});"
            out.line(wrap_signature(f"{'static ' if static else ''}{ret} {name}",
                                    self.declaration_params(func),
                                    f"{' override' if virtual else ''} {{ {code} }}"))

    def _chosen_init(self, cls: ClassInfo, out: Writer) -> None:
        """The runtime constructor for a class with several bases: the first in the MRO."""
        if cls.several_bases and cls.stub_bases() and not any(
                "__init__" in c.methods or self._generated_init(c) for c in cls.mro if not c.is_stub):
            out.line(f"using {self.class_ref(cls.stub_bases()[0])}::__init__;")

    # -- cooperative super() -----------------------------------------------
    def _super_calls(self, cls: ClassInfo) -> list[tuple[str, FuncInfo]]:
        """super().name() calls in this class that follow the object's real MRO."""
        if not cls.virtual_bases:
            return []
        found: dict[str, FuncInfo] = {}
        for func in self.class_functions(cls):
            for node in ast.walk(func.node):
                call = getattr(node, "call", None)
                if call is not None and call.kind in ("super", "matched") and call.targets:
                    found.setdefault(call.target.name, call.target)
        return sorted(found.items())

    def _super_next(self, cls: ClassInfo, start: ClassInfo, name: str) -> Optional[FuncInfo]:
        rest = cls.mro[cls.mro.index(start) + 1:]
        if name == "__init__":
            return next((c.own_constructor() for c in rest if not c.is_stub and c.own_constructor()), None)
        return next((c.methods[name] for c in rest if not c.is_stub and name in c.methods), None)

    def _super_forwards(self, cls: ClassInfo) -> list[tuple[str, FuncInfo, Optional[FuncInfo], bool]]:
        """(name, signature, implementation, is an override) of forwarding methods."""
        out = []
        for base in cls.mro:
            if base.is_stub:
                continue
            for name, shape in self._super_calls(base):
                target = self._super_next(cls, base, name)
                out.append((self.super_name(base, shape), shape, target, base is not cls))
        return out

    def _super_declarations(self, cls: ClassInfo, out: Writer) -> None:
        for name, shape, _, override in self._super_forwards(cls):
            params = ", ".join(f"{self.types.slot(p.info.var)} {p.info.cpp_name}"
                               for p in shape.params)
            head = f"{self.return_type(shape)} {name}({params})"
            out.line(f"{head} override;" if override else f"virtual {head};")

    def _super_definitions(self, cls: ClassInfo, out: Writer) -> None:
        for name, shape, target, _ in self._super_forwards(cls):
            mark = "" if target is not None else "[[maybe_unused]] "
            params = [f"{mark}{self.types.slot(p.info.var)} {p.info.cpp_name}" for p in shape.params]
            args = ", ".join(p.info.cpp_name for p in shape.params)
            ret = self.return_type(shape)
            if target is None:
                lines = [] if ret == "void" else [
                    f"return {self.types.convert(Ex('py::None', NONE), shape.ret).code};"]
            else:
                back = "" if ret == "void" else "return "
                lines = [f"{back}{self.class_ref(target.cls)}::{target.cpp_name}({args});"]
            self._write(out, f"{ret} {cls.cpp_name}::{name}({', '.join(params)}) {{", lines)
            out.blank()

    # -- the class statement -----------------------------------------------
    def class_statement(self, cls: ClassInfo) -> None:
        """What running `class C: ...` computes: attribute values and defaults."""
        for stmt in cls.node.body:
            if getattr(stmt, "skip", False):
                continue
            if isinstance(stmt, ast.FunctionDef) and hasattr(stmt, "func"):
                self.static_defaults(stmt.func)
            elif isinstance(stmt, ast.ClassDef):
                self.class_statement(stmt.cls)
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                self._class_assignment(cls, stmt)
            elif not isinstance(stmt, (ast.Pass, ast.Expr, ast.FunctionDef)):
                raise self.error(f"{type(stmt).__name__} statements in a class body are not "
                                 "supported", stmt)
        if getattr(cls, "enum_unique", False):
            self.out.line(f"{self.class_ref(cls)}::py_check_unique();")

    def _enum_member(self, cls: ClassInfo, info: VarInfo, value: ast.expr) -> None:
        name = self.class_ref(cls)
        call = getattr(value, "call", None)
        if call is not None and call.kind == "special" and call.target == "auto":
            code = f'{name}::py_auto("{info.name}")'
        else:
            code = self.value(value, cls.enum_value).code
        self.out.line(f'{name}::{info.cpp_name} = {name}::py_member("{info.name}", {code});')

    def _class_assignment(self, cls: ClassInfo, stmt) -> None:
        param = getattr(stmt, "field_param", None)
        if param is not None:
            if param.static_default:
                value = self.value(param.default, param.info.var)
                self.out.line(f"{self.class_ref(cls)}::{param.info.cpp_name}_default = "
                              f"{value.code};")
            return
        targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
        for target in targets:
            info = cls.class_attrs.get(getattr(target, "id", ""))
            if getattr(info, "is_enum_member", False):
                self._enum_member(cls, info, stmt.value)
                continue
            if info is None or stmt.value is None:
                continue
            if literal_default(stmt.value) is not None and info.default is stmt.value:
                continue
            value = self.value(stmt.value, info.var)
            self.out.line(f"{self.class_ref(cls)}::{info.cpp_name} = {value.code};")


__all__ = ["ClassMixin", "Bridge", "StubClass", "ANY", "type_of"]
