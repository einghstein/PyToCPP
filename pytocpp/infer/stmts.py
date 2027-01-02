"""Statements: flows into variables, function results, class bodies, patterns."""
from __future__ import annotations

import ast
from typing import Any, Optional

from ..model import (
    DYNAMIC_CLASS, ClassInfo, FuncInfo, PropertyInfo, Special, StubClass, VarInfo, WithManager,
)
from ..stubs import find_stub_method
from ..types import (
    ANY, FLOAT, BOOL, BOTTOM, INT, NONE, STR, ClassT, Con, FuncT, InstT, ModuleT, TupleT, Type, Var,
)
from .calls import CallMixin
from .classes import member
from .engine import REFERENCES, FuncRef
from .operators import MIXED
from .reach import falls_through, stored_variables


class StatementMixin(CallMixin):
    # -- blocks --------------------------------------------------------------
    def block(self, body: list[ast.stmt]) -> None:
        saved = self.narrow
        self.narrow = dict(saved)
        for i, stmt in enumerate(body):
            self.statement(stmt)
            if self.narrow:
                for info in stored_variables([stmt]):
                    self.narrow.pop(info, None)
            facts = self._facts_after(stmt)
            if facts:
                stored = stored_variables(body[i + 1:])
                self.narrow.update({v: t for v, t in facts.items() if v not in stored})
        self.narrow = saved

    def branch(self, body: list[ast.stmt], facts: dict[VarInfo, Type]) -> None:
        if facts:
            stored = stored_variables(body)
            facts = {v: t for v, t in facts.items() if v not in stored}
        with self.assuming(facts):
            self.block(body)

    def _facts_after(self, stmt: ast.stmt) -> dict[VarInfo, Type]:
        """`if not isinstance(x, C): return` proves x is a C from here on."""
        if isinstance(stmt, ast.If) and getattr(stmt, "const", None) is None \
                and not stmt.orelse and not falls_through(stmt.body):
            return self.negated(stmt.test)
        if isinstance(stmt, ast.Assert):
            return self.class_test(stmt.test)
        return {}

    def statement(self, node: ast.stmt) -> None:
        if getattr(node, "skip", False):
            return
        handler = getattr(self, "st_" + type(node).__name__, None)
        if handler is None:
            raise self.fail(f"{type(node).__name__} statements are not supported", node)
        handler(node)

    def st_Pass(self, node: ast.stmt) -> None:
        pass

    st_Break = st_Continue = st_Global = st_Nonlocal = st_Import = st_ImportFrom = st_Pass
    st_TypeAlias = st_Pass

    def st_Expr(self, node: ast.Expr) -> None:
        if isinstance(node.value, (ast.Yield, ast.YieldFrom)):
            node.value.unused = True                          # type: ignore[union-attr]
        if isinstance(node.value, ast.Constant) and node.value.value is ...:
            node.value.ty = NONE                              # type: ignore[attr-defined]
            return
        self.expr(node.value)

    # -- functions -----------------------------------------------------------
    def st_FunctionDef(self, node: ast.FunctionDef) -> None:
        func: Optional[FuncInfo] = getattr(node, "func", None)
        if func is None:
            return
        self.prepare_function(func)
        self.defaults(func)
        if func.cache_maxsize is not None:
            self.expr(func.cache_maxsize)
        if func.wraps is not None:
            self.expr(func.wraps)
        for d in node.decorator_list:                         # names of built-in decorators
            if d not in func.decorators:
                for n in ast.walk(d):
                    if isinstance(n, ast.expr) and not hasattr(n, "ty"):
                        n.ty = ANY                            # type: ignore[attr-defined]
        if func.decorated_as is None:
            return
        value = self.func_value(FuncRef(func))
        for d in reversed(func.decorators):
            value = self._decorate(d, value)
        self.flow(value, func.decorated_as.var)

    def _decorate(self, decorator: ast.expr, value: Type) -> Type:
        slot = self.slot(decorator, "decorated")
        self.flow(value, slot)
        result = self.slot(decorator, "decorator result")
        self.flow(self.apply(decorator, self._callee(decorator), [slot.type], "decorate"), result)
        return result.type

    def _callee(self, node: ast.expr) -> Type:
        t = self.ref(node)
        if isinstance(t, REFERENCES):
            node.ty = self.as_value(node, t)                  # type: ignore[attr-defined]
        return t

    def function_body(self, func: FuncInfo) -> None:
        node = func.node
        assert isinstance(node, ast.FunctionDef)
        self.block(node.body)
        func.falls_through = falls_through(node.body)
        if func.falls_through:
            if func.is_generator:
                assert func.gen_return_var is not None
                self.flow(NONE, func.gen_return_var)
            elif not (func.is_abstract or func.cls is not None and func.cls.is_protocol):
                self.flow(NONE, func.ret)

    def st_Return(self, node: ast.Return) -> None:
        func = self.func
        assert func is not None
        if isinstance(node.value, ast.Name) and isinstance(getattr(node.value, "sym", None), Special) \
                and node.value.sym.name == "NotImplemented":  # type: ignore[attr-defined]
            node.value.ty = ANY                               # type: ignore[attr-defined]
            if not func.returns_not_implemented:
                func.returns_not_implemented = True
                self.solver.changed = True
            return
        t = NONE if node.value is None else self.expr(node.value)
        slot = func.gen_return_var if func.is_generator else func.ret
        assert slot is not None
        self.flow(t, slot)
        if func.is_generator:
            self.box(slot)                                    # it travels as a py::Any

    # -- classes -------------------------------------------------------------
    def st_ClassDef(self, node: ast.ClassDef) -> None:
        cls: ClassInfo = node.cls                             # type: ignore[attr-defined]
        for stmt in node.body:
            if getattr(stmt, "skip", False):
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.ClassDef, ast.Pass)):
                self.statement(stmt)
            elif isinstance(stmt, ast.Expr):
                self.expr(stmt.value)
            elif isinstance(stmt, ast.AnnAssign):
                self._class_value(cls, stmt.target, stmt.value, stmt)
            elif isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    self._class_value(cls, target, stmt.value, stmt)

    def _class_value(self, cls: ClassInfo, target: ast.expr, value: Optional[ast.expr],
                     stmt: Any) -> None:
        info: VarInfo = target.sym                            # type: ignore[attr-defined]
        param = getattr(stmt, "field_param", None)
        if param is not None:
            if param.field_call:
                for n in ast.walk(value):                     # type: ignore[arg-type]
                    if isinstance(n, ast.expr) and not hasattr(n, "ty"):
                        n.ty = ANY                            # type: ignore[attr-defined]
            value = param.default
        if value is not None:
            if isinstance(value, ast.Call) and getattr(info, "is_enum_member", False) \
                    and self._is_auto(value):
                mixin = any(c.is_stub and c.name == "_StrMixinEnum" for c in cls.mro)
                if mixin:
                    raise self.fail(f"auto() in the class {cls.name}(str, Enum) is not supported", value,
                                    "Python gives '1', '2', ... here; write the strings, or use StrEnum")
                t: Type = STR if any(c.is_stub and c.name == "StrEnum" for c in cls.mro) else INT
                self.ref(value.func)
                value.func.ty = ANY                           # type: ignore[attr-defined]
                value.ty = t                                  # type: ignore[attr-defined]
                from ..model import CallInfo
                value.call = CallInfo("special", "auto")      # type: ignore[attr-defined]
            else:
                t = self.expr(value)
            self.flow(t, info.var)
            if getattr(info, "is_enum_member", False):
                assert cls.enum_value is not None
                self._enum_value(cls, value, t)
        target.ty = info.var.type                             # type: ignore[attr-defined]

    def _enum_value(self, cls: ClassInfo, value: ast.expr, t: Type) -> None:
        """`.value` of members; with an __init__, the tuple's items are its arguments."""
        assert cls.enum_value is not None
        self.flow(t, cls.enum_value)
        init = cls.find_method("__init__")
        if init is not None:
            args = [e.type for e in t.elems] if isinstance(t, TupleT) else [t]
            self.apply(value, FuncRef(init), args, "enum init")

    @staticmethod
    def _is_auto(node: ast.Call) -> bool:
        sym = getattr(node.func, "sym", None)
        return (getattr(node.func, "id", None) or getattr(node.func, "attr", None)) == "auto" \
            and not isinstance(sym, (FuncInfo, VarInfo)) and not node.args

    # -- assignment ----------------------------------------------------------
    def st_Assign(self, node: ast.Assign) -> None:
        t = self.expr(node.value)
        if self.store_hooked(node, node.targets, node.value):
            return
        for target in node.targets:
            self.assign(target, t)

    def st_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._annotate(node)
        if node.value is not None and self.store_hooked(node, [node.target], node.value):
            return
        if node.value is not None:
            self.assign(node.target, self.expr(node.value))
        elif isinstance(node.target, ast.Name):
            sym = getattr(node.target, "sym", None)
            node.target.ty = sym.var.type if isinstance(sym, VarInfo) else ANY   # type: ignore
        else:
            self.assign(node.target, BOTTOM)

    def _annotate(self, node: ast.AnnAssign) -> None:
        """The declared type is a seed for the variable (once)."""
        info = getattr(node.target, "sym", None)
        if not isinstance(info, VarInfo):
            return
        done = node.__dict__.setdefault("_memo", {})
        if "seeded" not in done:
            done["seeded"] = True
            scope = self.func.scope if self.func else self.module.scope   # type: ignore
            method = self.current_method()
            self.seed(node.annotation, info.var, scope, method.cls if method else None)

    def st_AugAssign(self, node: ast.AugAssign) -> None:
        if self.store_hooked(node, [node.target], node.value):
            return
        node.target.ctx = ast.Load()                          # read first
        if isinstance(node.target, ast.Subscript) and isinstance(t := self.expr(node.target.value), InstT) \
                and t.cls.container and self.inherited(t.cls, "__getitem__") and not self.inherited(t.cls, "__setitem__"):
            node.target.keeps_object = True                   # type: ignore[attr-defined]
        current = self.expr(node.target)
        value = self.expr(node.value)
        result = self.binary(node, node.op, current, value, node.value, inplace=True)
        node.result_ty = ANY if result is BOTTOM and self.settling else result   # type: ignore
        node.target.ctx = ast.Store()
        if isinstance(node.target, ast.Subscript):
            base, index = node.target.value.ty, node.target.slice.ty   # type: ignore[attr-defined]
            load_call = node.target.op_call                   # type: ignore[attr-defined]
            self.store_index(node.target, base, node.target.slice, index, result)
            node.target.load_call = load_call                 # type: ignore[attr-defined]
        elif isinstance(node.target, ast.Attribute):
            self.store_attribute(node.target, node.target.value.ty, result)   # type: ignore
        else:
            self.assign(node.target, result)

    def assign(self, target: ast.expr, t: Type) -> None:
        """A value of type ``t`` is stored into ``target``."""
        if isinstance(target, ast.Name):
            info = target.sym                                 # type: ignore[attr-defined]
            if not isinstance(info, VarInfo):
                raise self.fail(f"cannot assign to '{target.id}'", target)
            self.flow(t, info.var)
            target.ty = info.var.type                         # type: ignore[attr-defined]
        elif isinstance(target, (ast.Tuple, ast.List)):
            self._unpack(target, t)
        elif isinstance(target, ast.Attribute):
            self.name_the_object(target)
            base = self.ref(target.value)
            if isinstance(base, REFERENCES) and not isinstance(base, (ClassT, ModuleT)):
                base = self.expr(target.value)
            self.store_attribute(target, base, t)
        elif isinstance(target, ast.Subscript):
            base = self.expr(target.value)
            plain = self.contents(target.value, base, "__setitem__")
            if plain is not target.value:
                target.value, base = plain, self.expr(plain)
            index = self.expr(target.slice)
            self.store_index(target, base, target.slice, index, t)
            target.ty = ANY if t is BOTTOM and self.settling else t   # type: ignore[attr-defined]
        else:
            raise self.fail("unsupported assignment target", target)

    def _unpack(self, target: Any, t: Type) -> None:
        target.ty = ANY if t is BOTTOM and self.settling else t
        elems: Optional[list[Var]] = None
        if isinstance(t, TupleT):
            elems = list(t.elems)
        elif isinstance(t, InstT) and t.cls.is_namedtuple:
            elems = [p.info.var for p in t.cls.dataclass_fields]
        star = next((i for i, e in enumerate(target.elts) if isinstance(e, ast.Starred)), None)
        count = len(target.elts)
        if elems is not None:
            wrong = len(elems) != count if star is None else len(elems) < count - 1
            if wrong:
                self.error(f"cannot unpack {len(elems)} values into {count} targets", target)
                return
            if star is None:
                for sub, e in zip(target.elts, elems):
                    self.assign(sub, e.type)
                return
            after = count - star - 1
            for sub, e in zip(target.elts[:star], elems):
                self.assign(sub, e.type)
            for sub, e in zip(target.elts[star + 1:], elems[len(elems) - after:]):
                self.assign(sub, e.type)
            self._assign_rest(target.elts[star], [e.type for e in elems[star:len(elems) - after]])
            return
        item = self.elem_of(t, target, "unpacked")
        target.elem_ty = self.slot(target, "elem_ty")
        self.flow(item, target.elem_ty)
        for sub in target.elts:
            if isinstance(sub, ast.Starred):
                self._assign_rest(sub, [item])
            else:
                self.assign(sub, item)

    def _assign_rest(self, node: ast.Starred, items: list[Type]) -> None:
        rest = self.con(node, "rest", self.list_cls)
        for t in items:
            self.flow(t, rest.args[0])
        self.assign(node.value, rest)
        node.ty = rest                                        # type: ignore[attr-defined]

    def store_attribute(self, node: ast.Attribute, base: Type, t: Type) -> None:
        node.ty = ANY if t is BOTTOM and self.settling else t    # type: ignore[attr-defined]
        name = node.attr
        if isinstance(base, ModuleT):
            info = self.lookup.member(base.mod, name)
            if base.mod.is_stub and base.mod.name == "sys" and name in ("stdout", "stderr"):
                self.box(t)
                self.by_name("write", "flush", "isatty", "fileno", "close")
                self.program.replaces_streams = True
                self.access(node, "stream", info)
                return
            if not isinstance(info, VarInfo):
                raise self.fail(f"cannot assign to '{name}' of module '{base.mod.name}'", node)
            self.access(node, "module", info)
            self.flow(t, info.var)
            if not info.remote:
                info.remote = self.solver.changed = True
            return
        if isinstance(base, ClassT):
            self._store_class_attribute(node, base.cls, name, t)
            return
        if self.pending(base):
            node.access, node.sym = "dynamic", None           # type: ignore[attr-defined]
            return
        shared = self.shared_field(node, base, store=True)
        if shared is not None:
            self.access(node, "shared", shared)
            self.flow(t, shared.parts[0][1].var)
            return
        if base is ANY or base is NONE:                       # None: AttributeError at run time
            self._store_dynamic(node, base, name, t)
            return
        if isinstance(base, InstT) and getattr(node, "of_class", False):
            for cls in [*base.cls.all_subclasses(), base.cls]:    # any of them can be meant
                self._store_class_attribute(node, cls, name, t)
                self.program.class_stores.setdefault(name, set()).add(cls)
            self.program.class_reads.add(name)
            return
        if isinstance(base, InstT):
            self._store_instance(node, base, name, t)
            return
        cls = self.stub_class_of(base)
        if cls is not None and cls.is_open:
            self.box(t)
            self.access(node, "dynamic", None)
            return
        attr = None if cls is None else next((c.attrs[name] for c in cls.mro if name in c.attrs), None)
        found = None if attr is not None or cls is None else find_stub_method(cls, name)
        if found is not None and found[1][0].settable:
            self.access(node, "stubset", found[1][0])
            return
        if attr is None:
            self.error(f"cannot assign attribute '{name}' of a '{self.describe(base)}' object", node)
            return
        self.access(node, "stubattr", attr)
        owner = next(c for c in cls.mro if name in c.attrs)
        place = self.stub_attr_type(node, owner, (owner, attr), base)
        if place is FLOAT:                                    # what arrives is converted: v.x = 1
            node.ty = place                                   # type: ignore[attr-defined]
        elif cls.is_exception and name == "args":             # a tuple of any length
            self.box(t)
            node.ty = place                                   # type: ignore[attr-defined]

    def _store_dynamic(self, node: ast.Attribute, base: Type, name: str, t: Type) -> None:
        self.box(t)
        self.dynamic_attribute(node, base, name)
        if name not in self.dynamic_writes:
            self.dynamic_writes.add(name)
            self.solver.changed = True

    def _store_class_attribute(self, node: ast.Attribute, cls: Any, name: str, t: Type) -> None:
        if cls.is_stub or cls.is_enum:
            raise self.fail(f"cannot assign to attribute '{name}' of '{cls.name}'", node)
        found = cls.lookup(name)
        if found is not None and found[1] in ("method", "property"):
            raise self.fail(f"replacing the {found[1]} '{name}' at run time is not supported", node)
        if isinstance(t, (FuncT, FuncRef)):
            raise self.fail(f"attaching a function to class '{cls.name}' at run time is not supported",
                            node, "define it as a method of the class")
        info = cls.class_attrs.get(name)
        if info is None:
            if any(p.name == name for c in cls.mro if not c.is_stub for p in c.dataclass_fields):
                raise self.fail(f"assigning '{cls.name}.{name}', the default of a dataclass field, "
                                "is not supported", node)
            info = self.builder.late_attribute(cls, name, node)
            self.prepare_attribute(cls, info)
            for c in [*cls.mro, *cls.all_subclasses()]:
                other = None if c.is_stub else c.class_attrs.get(name) or c.fields.get(name)
                if other is not None:
                    self.solver.unify(other.var, info.var)
            self.solver.changed = True
        counted = self.memo(node, "counted", lambda: [])
        if info not in counted:
            counted.append(info)
            info.assign_count += 1
        self.access(node, "classattr", info)
        self.flow(t, info.var)

    def _store_instance(self, node: ast.Attribute, base: InstT, name: str, t: Type) -> None:
        cls = base.cls
        if not getattr(node, "forced", False) and self.hooked(node, "__setattr__"):
            raise self.fail("this form of assignment is not supported for a class with __setattr__", node,
                            "write x.name = value")
        found = member(cls, name)
        if found is not None and found[0] == "dynamic":
            self._store_dynamic(node, base, name, t)
            return
        if found is not None and found[0] == "property":
            prop: PropertyInfo = found[1]
            self.access(node, "property", prop)
            if prop.setter is not None:
                self.flow(t, prop.setter.params[0].info.var)
            elif prop.cached:
                self.flow(t, prop.getter.ret)
            elif self.in_try:                                 # AttributeError at run time
                self._store_dynamic(node, base, name, t)
            else:
                self.error(f"property '{name}' of '{cls.name}' object has no setter", node)
            return
        if found is not None and found[0] == "field" and cls.dataclass_opts.get("frozen") \
                and not getattr(node, "forced", False):
            if not self.in_try:
                self.error(f"cannot assign to field '{name}' of a frozen dataclass", node)
            self.dynamic_attribute(node, base, name)
            self.box(t)
            return
        if cls.is_enum and found is None:
            self.error(f"cannot assign attribute '{name}' of an enum member", node)
            return
        if cls.is_namedtuple and found is not None:
            self.error("namedtuple fields cannot be assigned", node)
            return
        info = self.builder.field(cls, name, node)
        if info is None:                                      # belongs to the runtime base class
            self.access(node, "stubattr", None)
            if cls.is_exception and name == "args":
                self.box(t)
                node.ty = self.memo(node, "args", lambda: Con(self.registry.cls("tuple"), (Var(ANY),)))   # type: ignore
            return
        if not getattr(info, "prepared", False):
            self.prepare_attribute(info.owner, info)
            self.solver.changed = True
        self.access(node, "field", info)
        self.flow(t, info.var)

    # -- control flow ----------------------------------------------------------
    def st_If(self, node: ast.If) -> None:
        const = node.const                                    # type: ignore[attr-defined]
        if const is not None:
            self.block(node.body if const else node.orelse)
            return
        facts = self.cond(node.test)
        saved = self.one_of
        self.one_of = {**saved, **self._name_tests(node.test, node.body)}
        self.branch(node.body, facts)
        self.one_of = saved
        self.branch(node.orelse, self.negated(node.test))

    def _name_tests(self, test: ast.expr, body: list[ast.stmt]) -> dict[VarInfo, frozenset[str]]:
        """`if name in ("x", "y")`: what ``name`` can be in the body, for getattr and setattr."""
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return {v: names for t in test.values for v, names in self._name_tests(t, body).items()}
        if not (isinstance(test, ast.Compare) and len(test.ops) == 1):
            return {}
        info, right = getattr(test.left, "sym", None), test.comparators[0]
        if isinstance(test.ops[0], ast.Eq):
            items = [right]
        elif isinstance(test.ops[0], ast.In) and isinstance(right, (ast.Tuple, ast.List, ast.Set)):
            items = right.elts
        else:
            return {}
        names = [e.value for e in items if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        if not isinstance(info, VarInfo) or info.assign_count > 1 or len(names) != len(items) \
                or info in stored_variables(body):
            return {}
        return {info: frozenset(names)}

    def st_While(self, node: ast.While) -> None:
        stored = stored_variables([node])
        self.narrow = {v: t for v, t in self.narrow.items() if v not in stored}
        facts = self.cond(node.test)
        self.branch(node.body, facts)
        self.block(node.orelse)

    def st_For(self, node: ast.For) -> None:
        stored = stored_variables([node])
        self.narrow = {v: t for v, t in self.narrow.items() if v not in stored}
        self.iterate(node, node.iter, node.target)
        self.block(node.body)
        self.block(node.orelse)

    def st_Try(self, node: ast.Try) -> None:
        stored = stored_variables([node])
        self.narrow = {v: t for v, t in self.narrow.items() if v not in stored}
        self.in_try += bool(node.handlers)
        self.block(node.body)
        self.in_try -= bool(node.handlers)
        for handler in node.handlers:
            self._handler(handler)
        self.block(node.orelse)
        self.block(node.finalbody)

    def _handler(self, node: ast.ExceptHandler) -> None:
        classes: list[Any] = []
        if node.type is not None:
            classes = self.class_operand(node.type)
        for c in classes:
            if c is not DYNAMIC_CLASS and (
                    not isinstance(c, (ClassInfo, StubClass)) or not c.is_exception):
                raise self.fail("only exception classes can be caught", node.type)
        node.exc_classes = classes                            # type: ignore[attr-defined]
        info: Optional[VarInfo] = node.info                   # type: ignore[attr-defined]
        if info is not None:
            for c in classes or [self.registry.cls("BaseException")]:
                if c is DYNAMIC_CLASS:
                    made = self.made_by(self.expr(node.type)) if len(classes) == 1 else ANY
                    if made is not BOTTOM or self.settling:
                        self.flow(made if made and made is not BOTTOM else ANY, info.var)
                else:
                    self.flow(Con(c) if c.is_stub else InstT(c), info.var)
        self.block(node.body)

    def st_Raise(self, node: ast.Raise) -> None:
        for part in (node.exc, node.cause):
            if part is None:
                continue
            t = self.ref(part)
            if isinstance(t, ClassT):
                if not t.cls.is_exception:
                    self.error("exceptions must derive from BaseException", part)
                if part is node.exc and not t.cls.is_stub:
                    self._apply_class(part, t.cls, [], "raise")
            elif isinstance(t, REFERENCES):
                self.error("exceptions must derive from BaseException", part)
            elif isinstance(t, (InstT, Con)) and not t.cls.is_exception:
                if isinstance(t, InstT) and any(c.is_exception for c in t.cls.all_subclasses()):
                    self.box(t)                               # a mixin: the object decides
                else:
                    self.error("exceptions must derive from BaseException", part)

    def st_Assert(self, node: ast.Assert) -> None:
        self.cond(node.test)
        if node.msg is not None:
            self.box(self.expr(node.msg))

    def st_Delete(self, node: ast.Delete) -> None:
        if len(node.targets) == 1 and self.hooked(node.targets[0], "__delattr__"):
            target = node.targets[0]
            call = self.hook_call(target, target.value, "__delattr__")   # type: ignore[attr-defined]
            node.__class__ = ast.Expr
            node.value = call                                 # type: ignore[attr-defined]
            self.solver.changed = True
            self.expr(call)
            return
        for target in node.targets:
            self._delete(target)

    def _delete(self, target: ast.expr) -> None:
        if isinstance(target, ast.Name):
            target.ty = target.sym.var.type                   # type: ignore[attr-defined]
        elif isinstance(target, ast.Subscript):
            base = self.expr(target.value)
            plain = self.contents(target.value, base, "__delitem__")
            if plain is not target.value:
                target.value, base = plain, self.expr(plain)
            index = self.expr(target.slice)
            self.delete_index(target, base, index)
            target.ty = NONE                                  # type: ignore[attr-defined]
        elif isinstance(target, (ast.Tuple, ast.List)):
            for sub in target.elts:
                self._delete(sub)
            target.ty = NONE                                  # type: ignore[attr-defined]
        else:
            raise self.fail("deleting attributes is not supported", target)

    # -- with --------------------------------------------------------------------
    def st_With(self, node: ast.With) -> None:
        managers = []
        for item in node.items:
            item.context_expr.in_with = True                  # type: ignore[attr-defined]
            t = self.expr(item.context_expr)
            manager, entered = self._manager(item, t)
            managers.append(manager)
            item.enter_ty = ANY if entered is BOTTOM and self.settling else entered   # type: ignore
            if item.optional_vars is not None:
                self.assign(item.optional_vars, entered)
        node.managers = managers                              # type: ignore[attr-defined]
        self.block(node.body)

    def _manager(self, item: ast.withitem, t: Type) -> tuple[WithManager, Type]:
        node = item.context_expr
        call = getattr(node, "call", None)
        if call is not None and isinstance(call.target, FuncInfo) and call.target.is_contextmanager:
            assert call.target.yield_var is not None
            return WithManager("contextmanager", call.target), call.target.yield_var.type
        if self.pending(t):
            return WithManager("dynamic"), BOTTOM
        if isinstance(t, InstT):
            enter, leave = self.dunder(t, "__enter__"), self.dunder(t, "__exit__")
            if isinstance(enter, FuncInfo) and isinstance(leave, FuncInfo):
                base_exc = Con(self.registry.cls("BaseException"))
                fixed = [p for p in leave.params if p.kind == "pos"]
                if len(fixed) < 3 and all(p.kind != "vararg" for p in leave.params):
                    self.error(f"__exit__() takes {len(fixed) + 1} positional arguments but 4 are given", node)
                for i, p in enumerate(fixed):
                    self.flow(base_exc if i == 1 else ANY, p.info.var)
                for p in leave.params:
                    if p.kind == "vararg":
                        self.open_param(p)
                return WithManager("user", enter, leave), enter.ret.type
            if MIXED in (enter, leave):
                self.box(t)
                return WithManager("dynamic"), ANY
        cls = self.stub_class_of(t)
        if cls is not None:
            found, leave_stub = find_stub_method(cls, "__enter__"), find_stub_method(cls, "__exit__")
            if found is not None and leave_stub is not None:
                result = self.stub_with_types(item, found[1], t, [])
                return WithManager("stub", found[1][0], leave_stub[1][0]), result or BOTTOM
        if t is NONE:                                         # `if x: with x: ...` with an x that is always None
            self.box(t)
        elif t is not ANY:
            self.error(f"'{self.describe(t)}' object does not support the context manager "
                       "protocol", node)
        return WithManager("dynamic"), ANY

    # -- match -------------------------------------------------------------------
    def st_Match(self, node: ast.Match) -> None:
        subject = self.expr(node.subject)
        for case in node.cases:
            self.pattern_match(case.pattern, subject)
            rebound = stored_variables([case.pattern] + ([case.guard] if case.guard is not None else []))
            facts = {v: t for v, t in self.pattern_facts(node.subject, case.pattern).items() if v not in rebound}
            if case.guard is not None:
                with self.assuming(facts):
                    facts = {**facts, **self.cond(case.guard)}
            self.branch(case.body, facts)

    def pattern_facts(self, subject: ast.expr, p: ast.pattern) -> dict[VarInfo, Type]:
        """`match x: case C(...)` proves that x is a C, just as isinstance() does."""
        while isinstance(p, ast.MatchAs) and p.pattern is not None:
            p = p.pattern
        if isinstance(subject, ast.Tuple) and isinstance(p, ast.MatchSequence) \
                and len(subject.elts) == len(p.patterns) \
                and not any(isinstance(e, (ast.Starred, ast.MatchStar)) for e in [*subject.elts, *p.patterns]):
            return {v: t for e, sub in zip(subject.elts, p.patterns) for v, t in self.pattern_facts(e, sub).items()}
        if not isinstance(subject, ast.Name):
            return {}
        choices = p.patterns if isinstance(p, ast.MatchOr) else [p]
        classes = [getattr(c, "cls_info", None) for c in choices if isinstance(c, ast.MatchClass)]
        return self.class_fact(subject, classes) if len(classes) == len(choices) else {}

    def pattern_match(self, p: Any, t: Type) -> None:
        """Flow the parts of the subject into the captures; ``p.ty`` is what it meets."""
        p.ty = ANY if t is BOTTOM and self.settling else t
        info: Optional[VarInfo] = getattr(p, "info", None)
        if isinstance(p, ast.MatchValue):
            self.expr(p.value)
        elif isinstance(p, ast.MatchAs):
            narrowed = t
            if p.pattern is not None:
                self.pattern_match(p.pattern, t)
                narrowed = getattr(p.pattern, "matched", t)
            p.matched = narrowed
            if info is not None:
                self.flow(narrowed, info.var)
        elif isinstance(p, ast.MatchOr):
            for sub in p.patterns:
                self.pattern_match(sub, t)
        elif isinstance(p, ast.MatchSequence):
            self._sequence_pattern(p, t)
        elif isinstance(p, ast.MatchMapping):
            self._mapping_pattern(p, t, info)
        elif isinstance(p, ast.MatchClass):
            self._class_pattern(p, t)

    def _sequence_pattern(self, p: ast.MatchSequence, t: Type) -> None:
        t = self.matched_contents(p, t, "list", "__len__", "__getitem__", "__iter__")
        star = next((i for i, s in enumerate(p.patterns) if isinstance(s, ast.MatchStar)), None)
        fixed = isinstance(t, TupleT) and (len(t.elems) == len(p.patterns) if star is None
                                           else len(t.elems) >= len(p.patterns) - 1)
        listy = t is ANY or isinstance(t, TupleT) or self.is_con(t, "list", "tuple") \
            or isinstance(t, Con) and t.cls.name in ("deque", "range")
        item = self.elem_of(t, p, "item") if listy else BOTTOM
        if isinstance(t, InstT) and t.cls.is_namedtuple:
            raise self.fail("sequence patterns on a namedtuple are not supported", p,
                            f"use the class pattern {t.cls.name}(...)")
        for i, sub in enumerate(p.patterns):
            if isinstance(sub, ast.MatchStar):
                rest = self.con(sub, "rest", self.list_cls)
                if fixed:
                    after = len(p.patterns) - i - 1
                    for e in t.elems[i:len(t.elems) - after]:     # type: ignore[attr-defined]
                        self.flow(e.type, rest.args[0])
                else:
                    self.flow(item, rest.args[0])
                sub.ty = rest                                 # type: ignore[attr-defined]
                info = sub.info                               # type: ignore[attr-defined]
                if info is not None:
                    self.flow(rest, info.var)
            elif fixed:
                j = i if star is None or i < star else len(t.elems) - (len(p.patterns) - i)  # type: ignore
                self.pattern_match(sub, t.elems[j].type)      # type: ignore[attr-defined]
            else:
                self.pattern_match(sub, item)

    def _mapping_pattern(self, p: ast.MatchMapping, t: Type, info: Optional[VarInfo]) -> None:
        t = self.matched_contents(p, t, "dict", "__len__", "__getitem__", "__iter__", "get", "keys")
        args = t.cls.base_args(t, self.dict_cls) if self.is_con(t, "dict") else None  # type: ignore
        for key in p.keys:
            self.expr(key)
        value = args[1].type if args else ANY if t is ANY else BOTTOM
        for sub in p.patterns:
            self.pattern_match(sub, value)
        if info is not None:
            rest = self.con(p, "rest", self.dict_cls, 2)
            if args:
                self.flow(args[0], rest.args[0])
                self.flow(args[1], rest.args[1])
            elif t is ANY:
                self.flow(ANY, rest.args[0])
                self.flow(ANY, rest.args[1])
            self.flow(rest, info.var)

    def _class_pattern(self, p: ast.MatchClass, t: Type) -> None:
        found = self.class_operand(p.cls)
        cls = found[0]
        p.cls_info = cls                                      # type: ignore[attr-defined]
        if isinstance(cls, Special) or isinstance(cls, ClassInfo) and cls.is_protocol:
            narrowed: Type = t                                # `case Mapping():` proves no class
            if p.patterns or p.kwd_patterns:
                raise self.fail(f"patterns inside '{cls.name}()' are not supported", p)
            p.fields = []                                     # type: ignore[attr-defined]
        elif isinstance(cls, ClassInfo):
            narrowed = InstT(cls)
            names = list(getattr(cls, "match_args", None)
                         or [q.name for q in cls.dataclass_fields if q.init])
            if len(p.patterns) > len(names):
                raise self.fail(f"{cls.name}() accepts {len(names)} positional sub-patterns", p)
            fields = [(n, sub) for n, sub in zip(names, p.patterns)]
            fields += list(zip(p.kwd_attrs, p.kwd_patterns))
            p.fields = []                                     # type: ignore[attr-defined]
            for i, (name, sub) in enumerate(fields):
                holder = self.memo(p, ("field", i), lambda: ast.copy_location(
                    ast.Attribute(ast.copy_location(ast.Name("_", ast.Load()), p), "", ast.Load()), p))
                holder.attr = name
                holder.value.ty = narrowed
                field = self.attribute(holder, narrowed, name)
                holder.ty = ANY if field is BOTTOM and self.settling else field
                p.fields.append((holder, sub))                # type: ignore[attr-defined]
                self.pattern_match(sub, holder.ty if self.settling else field)
        elif isinstance(cls, StubClass):
            prim = self.patterns._type(self.patterns.user(p.cls, self.module.scope))   # type: ignore
            narrowed = t if t is not ANY else prim if prim is not INT and prim is not BOTTOM else t
            if self.program.has_value_enums(cls.name):        # `case str(x)`: x stays what it is
                narrowed = t
            if cls.name in ("list", "dict", "set", "tuple", "frozenset") and t is ANY:
                narrowed = self.memo(p, "narrowed", lambda: Con(
                    cls, tuple(Var(ANY) for _ in cls.type_params)))
            if p.kwd_patterns or len(p.patterns) > 1:
                raise self.fail(f"attribute patterns on '{cls.name}' are not supported", p)
            for sub in p.patterns:
                self.pattern_match(sub, narrowed)
            p.fields = []                                     # type: ignore[attr-defined]
        else:
            raise self.fail("unsupported class pattern", p)
        p.matched = narrowed                                  # type: ignore[attr-defined]


__all__ = ["StatementMixin", "BOOL", "STR"]
