"""Classes: bases, MRO, methods, properties, fields, dataclasses, enums, namedtuples."""
from __future__ import annotations

import ast
import importlib
import os
import warnings
from pathlib import Path
from typing import Any, Optional

from ..errors import TranslateError
from ..loader import LIBRARY
from ..model import (
    ClassInfo, FuncInfo, ParamInfo, PropertyInfo, Special, StubClass, VarInfo,
)
from ..names import cpp_ident
from ..stubs import find_stub_attr, find_stub_method
from ..types import Var
from .declare import Declarer, is_constant
from .symbols import Lookup, Scope, is_special

UNSUPPORTED_METHODS = {
    "__new__": "object creation cannot be customised in the C++ program",
    "__class_getitem__": "classes are created at compile time",
    "__getattribute__": "attribute access is resolved at compile time",
    "__get__": "user descriptors are not supported",
    "__set__": "user descriptors are not supported",
    "__set_name__": "user descriptors are not supported",
    "__del__": "finalizers are not supported",
}
_IGNORED_DECORATORS = {"override", "final", "runtime_checkable", "overload"}


def clone_ast(node: Any) -> Any:
    """A deep copy of the syntax only, without annotations made by inference."""
    if isinstance(node, ast.AST):
        new = type(node)()
        for name in node._fields:
            if hasattr(node, name):
                setattr(new, name, clone_ast(getattr(node, name)))
        for name in ("lineno", "col_offset", "end_lineno", "end_col_offset"):
            if hasattr(node, name):
                setattr(new, name, getattr(node, name))
        for name in ("const",):
            if hasattr(node, name):
                setattr(new, name, getattr(node, name))
        return new
    if isinstance(node, list):
        return [clone_ast(x) for x in node]
    return node


# --------------------------------------------------------------------------
# Decorators of plain functions
# --------------------------------------------------------------------------
def classify_function(func: FuncInfo, scope: Scope, lookup: Lookup, declarer: Declarer) -> None:
    """Recognise built-in decorators; what is left makes the name a variable."""
    node = func.node
    if isinstance(node, ast.Lambda):
        return
    left: list[ast.expr] = []
    for d in node.decorator_list:
        if not common_decorator(func, d, scope, lookup):
            left.append(d)
    func.user_decorators = left                               # type: ignore[attr-defined]
    if not left:
        return
    if func.kind not in ("function", "nested"):
        raise TranslateError("user decorators on methods are not supported", left[0],
                             func.module.path)
    if func.decorated_as is None:
        module_level = scope.func is None
        info = VarInfo(func.name, cpp_ident(func.name), "global" if module_level else "local",
                       Var(), scope.owner, node)
        info.bindings = []                                    # type: ignore[attr-defined]
        scope.names[func.name] = info
        if module_level:
            scope.module.globals[func.name] = info
            func.cpp_name = declarer.unique(scope.module, func.cpp_name + "_undecorated")
        else:
            scope.func.locals[func.name] = info               # type: ignore[union-attr]
            func.cpp_name += "_undecorated"
        func.decorated_as = info


def common_decorator(func: FuncInfo, d: ast.expr, scope: Scope, lookup: Lookup) -> bool:
    target = d.func if isinstance(d, ast.Call) else d
    symbol = lookup.static(target, scope)
    if not isinstance(symbol, Special):
        return False
    if symbol.name in ("cache", "lru_cache"):
        func.cache = True
        if isinstance(d, ast.Call):
            for value in d.args + [k.value for k in d.keywords if k.arg == "maxsize"]:
                func.cache_maxsize = value
        elif symbol.name == "lru_cache":
            func.cache_maxsize = ast.copy_location(ast.Constant(128), d)
        return True
    if symbol.name == "wraps" and isinstance(d, ast.Call) and d.args:
        func.wraps = d.args[0]
        return True
    if symbol.name == "contextmanager":
        func.is_contextmanager = True
        return True
    if symbol.name == "abstractmethod":
        func.is_abstract = True
        return True
    return symbol.name in _IGNORED_DECORATORS


# --------------------------------------------------------------------------
def check_hook(cls: ClassInfo, node: ast.FunctionDef) -> None:
    """__setattr__ and __delattr__ have to do the work themselves: there is nothing to hand it on to."""
    for n in ast.walk(node):
        passes_on = isinstance(n, ast.Attribute) and (n.attr == "__dict__" or n.attr == node.name and ast.unparse(
            n.value) in ("object", "super()"))
        if passes_on or isinstance(n, ast.Name) and n.id in ("setattr", "delattr", "vars"):
            raise TranslateError(f"{node.name} that stores attributes of the object itself is not supported", n,
                                 cls.module.path, "keep the values in a dictionary of your own, or write a property "
                                 "with a setter for each attribute that needs a check")


def has_hook(cls: ClassInfo, name: str) -> bool:
    return cls.find_method(name) is not None


def _split_unpacking(stmt: ast.stmt) -> list[ast.stmt]:
    """``a, b = x, y`` in a class body as two assignments, when the order cannot matter."""
    if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], (ast.Tuple, ast.List))
            and isinstance(stmt.value, (ast.Tuple, ast.List))):
        return [stmt]
    targets, values = stmt.targets[0].elts, stmt.value.elts
    names = {t.id for t in targets if isinstance(t, ast.Name)}
    if len(names) != len(values) or len(targets) != len(values) \
            or any(isinstance(v, ast.Starred) for v in values) \
            or any(isinstance(n, ast.Name) and n.id in names for n in ast.walk(stmt.value)):
        return [stmt]
    return [ast.copy_location(ast.Assign([t], v), stmt) for t, v in zip(targets, values)]


class ClassBuilder:
    def __init__(self, lookup: Lookup, declarer: Declarer):
        self.lookup = lookup
        self.declarer = declarer
        self.done: set[ClassInfo] = set()
        self.ordered: list[ClassInfo] = []

    def fail(self, message: str, node: Optional[ast.AST], cls: ClassInfo,
             hint: Optional[str] = None) -> TranslateError:
        return TranslateError(message, node or cls.node, cls.module.path, hint)

    def build(self, cls: ClassInfo, active: tuple = ()) -> None:
        """Bases first, then the class itself."""
        if cls in self.done:
            return
        if cls in active:
            raise self.fail(f"class '{cls.name}' inherits from itself", None, cls)
        self._bases(cls, active + (cls,))
        self.done.add(cls)
        self.ordered.append(cls)
        self._decorators(cls)
        self._body(cls)
        self._dataclass_fields(cls)
        self._known_hooks(cls)
        for base, method in getattr(cls.node, "asked", ()):
            if cls.lookup(method) is None and not any(find_stub_method(s, method) for s in cls.stub_bases()):
                raise self.fail(f"'{cls.name}' is derived from {base} but has no {method}()", None, cls)

    def _known_hooks(self, cls: ClassInfo) -> None:
        """A class derived from one of pytocpp/library: Python's own class may have more
        methods.  To override one that ours never calls would silently do nothing."""
        if LIBRARY in Path(cls.module.path).parents:
            return
        for base in cls.mro[1:]:
            if base.is_stub or LIBRARY not in Path(base.module.path).parents:
                continue
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            try:
                with warnings.catch_warnings():      # what pygame says about itself is not about this program
                    warnings.simplefilter("ignore")
                    real = getattr(importlib.import_module(base.module.name), base.name, None)
            except ImportError:                      # pygame need not be installed
                return
            for name, method in cls.methods.items():
                if name in dir(real) and name not in dir(object) and base.find_method(name) is None:
                    raise self.fail(f"{base.module.name}.{base.name}.{name}() is not in the C++ library, "
                                    "so overriding it would have no effect", method.node, cls)
            return

    # -- bases and MRO -------------------------------------------------------
    def _bases(self, cls: ClassInfo, active: tuple) -> None:
        cls.protocol_base = False                             # type: ignore[attr-defined]
        cls.decls = {}                                        # type: ignore[attr-defined]
        cls.dynamic_names = set()                             # type: ignore[attr-defined]
        scope = cls.scope.parent                              # type: ignore[attr-defined]
        if getattr(cls.node, "is_namedtuple_call", False):
            cls.is_namedtuple = True
        bases = cls.node.bases
        if len(bases) == 2:                                   # class C(str, Enum)
            first, second = (self.lookup.static(b, scope) for b in bases)
            if isinstance(first, StubClass) and isinstance(second, StubClass) \
                    and first.module == "builtins" and first.name in ("int", "str") \
                    and second.name == "Enum":
                mixin = self.lookup.registry.module("enum").classes[   # type: ignore
                    f"_{first.name.capitalize()}MixinEnum"]
                cls.bases.append(mixin)
                bases = []
        for expr in bases:
            target = expr.value if isinstance(expr, ast.Subscript) else expr
            symbol = self.lookup.static(target, scope)
            if isinstance(symbol, Special):
                if symbol.name in ("Generic", "ABC"):
                    continue
                if symbol.name == "Protocol":
                    cls.is_protocol = True
                    continue
                if symbol.name == "NamedTuple":
                    cls.is_namedtuple = True
                    continue
            if isinstance(symbol, StubClass):
                if symbol.is_object:
                    continue
                if symbol.module == "builtins" and symbol.name == "str" and getattr(cls.node, "is_str_class", False):
                    symbol = self.lookup.registry.module("enum").classes["_StrClass"]    # type: ignore
                if not symbol.subclassable:
                    raise self.fail(f"subclassing '{symbol.name}' is not supported", expr, cls,
                                    f"keep a {symbol.name} in a field instead")
                cls.bases.append(symbol)
                continue
            if isinstance(symbol, ClassInfo):
                self.build(symbol, active)
                if symbol in cls.bases:
                    raise self.fail(f"duplicate base class {symbol.name}", expr, cls)
                cls.bases.append(symbol)
                symbol.subclasses.append(cls)
                continue
            raise self.fail(f"unsupported base class '{ast.unparse(expr)}'", expr, cls)
        root = self.lookup.registry.cls("object")
        cls.mro = [cls] + self._merge([list(b.mro) for b in cls.bases] + [list(cls.bases)], cls)
        if root not in cls.mro:
            cls.mro.append(root)
        cls.is_exception = any(c.is_exception for c in cls.mro[1:])
        cls.is_enum = any(c.is_stub and c.name == "Enum" for c in cls.mro)
        cls.is_namedtuple |= any(not c.is_stub and c.is_namedtuple for c in cls.mro[1:])
        if cls.is_enum:
            cls.enum_value = Var()
            for stmt in cls.node.body if cls.value_kind else ():
                if isinstance(stmt, ast.FunctionDef) and stmt.name in ("__eq__", "__ne__"):
                    raise self.fail(f"an enum whose members are also {cls.value_kind} values cannot have "
                                    f"its own {stmt.name}", stmt, cls, "derive from Enum, or give the "
                                    "comparison a name of its own")

    def _merge(self, lists: list[list], cls: ClassInfo) -> list:
        """C3 linearisation; ``object`` always comes last."""
        lists = [[c for c in l if not (c.is_stub and c.is_object)] for l in lists]
        out: list = []
        lists = [l for l in lists if l]
        while lists:
            for l in lists:
                head = l[0]
                if not any(head in other[1:] for other in lists):
                    break
            else:
                raise self.fail("cannot create a consistent method resolution order", None, cls)
            out.append(head)
            lists = [[c for c in l if c is not head] for l in lists]
            lists = [l for l in lists if l]
        return out

    # -- decorators ----------------------------------------------------------
    def _decorators(self, cls: ClassInfo) -> None:
        scope = cls.scope.parent                              # type: ignore[attr-defined]
        for d in cls.node.decorator_list:
            symbol = self.lookup.static(d.func if isinstance(d, ast.Call) else d, scope)
            if is_special(symbol, "dataclass"):
                cls.is_dataclass = True
                cls.dataclass_opts = {"init": True, "repr": True, "eq": True, "order": False,
                                      "frozen": False, "kw_only": False, "unsafe_hash": False}
                for k in d.keywords if isinstance(d, ast.Call) else []:
                    if not isinstance(k.value, ast.Constant) or k.arg is None:
                        raise self.fail("dataclass options must be constants", d, cls)
                    if k.arg not in (*cls.dataclass_opts, "slots", "match_args"):
                        raise self.fail(f"dataclass option '{k.arg}' is not supported", d, cls)
                    cls.dataclass_opts[k.arg] = bool(k.value.value)
            elif is_special(symbol, "total_ordering"):
                cls.total_ordering = True
            elif is_special(symbol, *_IGNORED_DECORATORS):
                pass
            elif isinstance(symbol, list) and symbol[0].name == "unique":
                cls.enum_unique = True                        # type: ignore[attr-defined]
            else:
                raise self.fail(f"class decorator '{ast.unparse(d)}' is not supported", d, cls)

    # -- class body ----------------------------------------------------------
    def _body(self, cls: ClassInfo) -> None:
        body = cls.node.body
        body[:] = [part for stmt in body for part in _split_unpacking(stmt)]
        i = 0
        while i < len(body):
            stmt = body[i]
            if isinstance(stmt, ast.Assign):
                body[i] = self._assign(cls, stmt)
                stmt = body[i]
            if isinstance(stmt, ast.FunctionDef):
                self._method(cls, stmt)
            elif isinstance(stmt, ast.AnnAssign):
                self._declaration(cls, stmt)
            elif isinstance(stmt, (ast.ClassDef, ast.Pass, ast.Assign)) or (
                    isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)):
                pass
            else:
                raise self.fail("only definitions and simple assignments are supported in a "
                                "class body", stmt, cls)
            i += 1
        cls.is_abstract = any(self._is_abstract(cls, n) for c in cls.mro if not c.is_stub
                              for n in (*c.methods, *c.properties))

    def _is_abstract(self, cls: ClassInfo, name: str) -> bool:
        found = cls.lookup(name)
        if found is None:
            return False
        _, kind, info = found
        return info.is_abstract if kind == "method" else \
            info.getter.is_abstract if kind == "property" else False

    def _method(self, cls: ClassInfo, node: ast.FunctionDef) -> None:
        func: Optional[FuncInfo] = getattr(node, "func", None)
        if func is None:                                      # @overload
            return
        scope = cls.scope                                     # type: ignore[attr-defined]
        if node.name in UNSUPPORTED_METHODS:
            raise self.fail(f"{node.name} is not supported: {UNSUPPORTED_METHODS[node.name]}",
                            node, cls)
        if node.name in ("__setattr__", "__delattr__"):
            check_hook(cls, node)
        left, kind, cached = [], "method", False
        for d in node.decorator_list:
            symbol = self.lookup.static(d, scope)
            if is_special(symbol, "property"):
                kind = "property"
            elif is_special(symbol, "cached_property"):
                kind, cached = "property", True
            elif is_special(symbol, "staticmethod", "classmethod"):
                kind = symbol.name
            elif isinstance(d, ast.Attribute) and isinstance(d.value, ast.Name) \
                    and d.attr in ("setter", "getter", "deleter"):
                if d.attr != "setter":
                    raise self.fail(f"property {d.attr}s are not supported", d, cls)
                kind = "setter"
            elif not common_decorator(func, d, scope, self.lookup):
                left.append(d)
        func.user_decorators = left                           # type: ignore[attr-defined]
        if left:
            raise self.fail("user decorators on methods are not supported", left[0], cls)
        if node.name in ("__init__",) and func.is_generator:
            raise self.fail("__init__ cannot be a generator", node, cls)
        func.kind = kind
        if kind != "staticmethod":
            self.declarer.take_self(func)
        if kind == "property":
            if func.params:
                raise self.fail("a property getter takes only self", node, cls)
            cls.properties[node.name] = PropertyInfo(node.name, func, cached=cached)
        elif kind == "setter":
            prop = cls.properties.get(node.name)
            if prop is None:
                inherited = cls.lookup(node.name)
                if inherited is None or inherited[1] != "property":
                    raise self.fail(f"no property named '{node.name}'", node, cls)
                prop = PropertyInfo(node.name, inherited[2].getter, cached=inherited[2].cached)
                cls.properties[node.name] = prop
            func.cpp_name = f"set_{func.cpp_name}"
            prop.setter = func
        else:
            cls.methods[node.name] = func
            cls.properties.pop(node.name, None)

    def _assign(self, cls: ClassInfo, stmt: ast.Assign) -> ast.stmt:
        scope = cls.scope                                     # type: ignore[attr-defined]
        value = stmt.value
        for target in stmt.targets:
            if not isinstance(target, ast.Name):
                raise self.fail("only simple names can be assigned in a class body", stmt, cls)
        name = stmt.targets[0].id                             # type: ignore[attr-defined]
        if name in ("__slots__", "__match_args__"):
            stmt.skip = True                                  # type: ignore[attr-defined]
            if name == "__match_args__" and isinstance(value, ast.Tuple):
                cls.match_args = [getattr(e, "value", None) for e in value.elts]   # type: ignore
            return stmt
        if isinstance(value, ast.Name) and isinstance(scope.names.get(value.id), FuncInfo) \
                and len(stmt.targets) == 1:
            return self._alias_method(cls, name, scope.names[value.id])     # __rmul__ = __mul__
        if isinstance(value, ast.Constant) and value.value is None and name == "__hash__":
            cls.unhashable = True                             # type: ignore[attr-defined]
            stmt.skip = True                                  # type: ignore[attr-defined]
            return stmt
        if isinstance(value, ast.Call) and is_special(self.lookup.static(value.func, scope),
                                                      "property"):
            stmt.skip = True                                  # type: ignore[attr-defined]
            self._property_call(cls, name, value)
            return stmt
        if isinstance(value, ast.Lambda) and not cls.is_enum:
            raise self.fail("a lambda as class attribute is not supported", stmt, cls,
                            "write a method instead")
        for target in stmt.targets:
            assert isinstance(target, ast.Name)
            if cls.is_enum and not target.id.startswith("_"):
                info = self._attribute(cls, target.id, value, stmt)
                cls.enum_members.append((target.id, value))
                info.is_enum_member = True                    # type: ignore[attr-defined]
            else:
                self._attribute(cls, target.id, value, stmt)
        return stmt

    def _alias_method(self, cls: ClassInfo, name: str, func: FuncInfo) -> ast.stmt:
        node = clone_ast(func.node)
        node.name = name
        self.declarer.function(node, cls.scope)               # type: ignore[attr-defined]
        return node

    def _property_call(self, cls: ClassInfo, name: str, call: ast.Call) -> None:
        parts = []
        for arg in call.args[:2]:
            func = cls.methods.get(arg.id) if isinstance(arg, ast.Name) else None
            if func is None:
                raise self.fail("property() needs methods of the same class", call, cls)
            parts.append(func)
        cls.properties[name] = PropertyInfo(name, parts[0], parts[1] if len(parts) > 1 else None)

    def _attribute(self, cls: ClassInfo, name: str, value: Optional[ast.expr],
                   stmt: ast.stmt) -> VarInfo:
        info = cls.class_attrs.get(name)
        if info is None:
            info = VarInfo(name, cpp_ident(name), "classattr", Var(), cls, stmt, default=value)
            info.bindings = []                                # type: ignore[attr-defined]
            info.late = value is None                         # type: ignore[attr-defined]
            cls.class_attrs[name] = info
        cls.scope.names[name] = info                          # type: ignore[attr-defined]
        return info

    def late_attribute(self, cls: ClassInfo, name: str, node: ast.AST) -> VarInfo:
        """`Class.name = value` for an attribute the class body does not define."""
        info = self._attribute(cls, name, None, node)         # type: ignore[arg-type]
        info.assign_count = 1                                 # it was something else before
        for c in [*cls.mro, *cls.all_subclasses()]:
            if not c.is_stub and name in c.fields:            # both exist as C++ members
                info.cpp_name = cpp_ident(f"{name}_default")
                if c.fields[name].init_from_classattr is None:
                    c.fields[name].init_from_classattr = info
        self.link_attributes()
        return info

    def link_attributes(self) -> None:
        """Which class attributes hide one of a base class, and which only follow it."""
        for cls in self.ordered:
            for name, info in cls.class_attrs.items():
                hidden = [b.class_attrs[name] for b in cls.mro[1:]
                          if not b.is_stub and name in b.class_attrs]
                for base in hidden:
                    base.overridden = True
                if hidden and getattr(info, "late", False):
                    info.follows, info.inherits = hidden[0], True

    def settle_inherited(self) -> None:
        """Fields that show a class attribute which changes after the object was made."""
        for cls in self.ordered:
            for name, info in cls.fields.items():
                if info.init_from_classattr is not None:
                    sources = [info.init_from_classattr, *(
                        s.class_attrs[name] for s in cls.all_subclasses() if name in s.class_attrs)]
                    info.inherits = any(s.assign_count > 1 for s in sources)

    def _declaration(self, cls: ClassInfo, stmt: ast.AnnAssign) -> None:
        if not isinstance(stmt.target, ast.Name):
            raise self.fail("unsupported declaration in a class body", stmt, cls)
        name = stmt.target.id
        scope = cls.scope                                     # type: ignore[attr-defined]
        wrapper = stmt.annotation.value if isinstance(stmt.annotation, ast.Subscript) \
            else stmt.annotation
        symbol = self.lookup.static(wrapper, scope)
        is_classvar = is_special(symbol, "ClassVar") or (
            isinstance(stmt.annotation, ast.Constant) and "ClassVar" in str(stmt.annotation.value))
        if (cls.is_dataclass or cls.is_namedtuple) and not is_classvar:
            if is_special(symbol, "KW_ONLY"):
                cls.kw_only_rest = True                       # type: ignore[attr-defined]
                stmt.skip = True                              # type: ignore[attr-defined]
                return
            if getattr(symbol, "name", "") == "InitVar":
                raise self.fail("InitVar is not supported", stmt, cls)
            self._own_field(cls, name, stmt)
        elif stmt.value is not None:
            info = self._attribute(cls, name, stmt.value, stmt)
            info.annotation = stmt.annotation                 # type: ignore[attr-defined]
        else:
            cls.decls[name] = stmt.annotation                 # type: ignore[attr-defined]
            stmt.skip = True                                  # type: ignore[attr-defined]
            scope.names.pop(name, None)

    # -- dataclasses and namedtuples ------------------------------------------
    def _own_field(self, cls: ClassInfo, name: str, stmt: ast.AnnAssign) -> None:
        stmt.is_field = True                                  # type: ignore[attr-defined]
        inherited = cls.lookup(name)
        if inherited is not None and inherited[1] == "field":
            info = inherited[2]
        else:
            info = VarInfo(name, cpp_ident(name), "field", Var(), cls, stmt, assign_count=1)
            info.bindings = []                                # type: ignore[attr-defined]
            cls.fields[name] = info
        cls.scope.names[name] = info                          # type: ignore[attr-defined]
        kw_only = cls.dataclass_opts.get("kw_only", False) or getattr(cls, "kw_only_rest", False)
        param = ParamInfo(name, "kwonly" if kw_only else "pos", info)
        param.annotation = stmt.annotation                    # type: ignore[attr-defined]
        param.module = cls.module                             # type: ignore[attr-defined]
        value = stmt.value
        if isinstance(value, ast.Call) and is_special(
                self.lookup.static(value.func, cls.scope), "field"):    # type: ignore[attr-defined]
            for k in value.keywords:
                if k.arg == "default":
                    param.default = k.value
                elif k.arg == "default_factory":
                    call = ast.copy_location(ast.Call(k.value, [], []), k.value)
                    param.default, param.default_factory = call, True
                    k.value = call
                elif k.arg in ("init", "repr", "compare", "kw_only") \
                        and isinstance(k.value, ast.Constant):
                    if k.arg == "kw_only":
                        param.kind = "kwonly" if k.value.value else "pos"
                    else:
                        setattr(param, k.arg, bool(k.value.value))
                elif k.arg not in ("hash", "metadata", "doc"):
                    raise self.fail(f"field option '{k.arg}' is not supported", value, cls)
        else:
            param.default = value
        param.field_call = isinstance(value, ast.Call) and param.default is not value   # type: ignore
        param.static_default = not param.default_factory and param.default is not None \
            and not is_constant(param.default)
        stmt.field_param = param                              # type: ignore[attr-defined]
        cls.own_params = getattr(cls, "own_params", []) + [param]      # type: ignore[attr-defined]

    def _dataclass_fields(self, cls: ClassInfo) -> None:
        if not (cls.is_dataclass or cls.is_namedtuple):
            return
        merged: dict[str, ParamInfo] = {}
        for c in reversed(cls.mro):
            if not c.is_stub and (c.is_dataclass or c.is_namedtuple):
                for p in getattr(c, "own_params", []):
                    merged[p.name] = p
        ordered = cls.stored_fields = list(merged.values())
        cls.dataclass_fields = [p for p in ordered if p.kind == "pos"] + \
                               [p for p in ordered if p.kind == "kwonly"]
        seen_default = False
        for p in cls.dataclass_fields:
            if p.kind != "pos" or not p.init:
                continue
            if p.default is None and seen_default:
                raise self.fail(f"non-default argument '{p.name}' follows default argument",
                                None, cls)
            seen_default |= p.default is not None

    # -- after all classes are built -----------------------------------------
    def finish(self) -> None:
        for cls in self.ordered:
            if any(c.several_bases for c in cls.mro if not c.is_stub):
                for c in cls.mro:
                    if not c.is_stub:
                        c.virtual_bases = True
        self.link_attributes()

    # -- fields (names are resolved now) -------------------------------------
    def collect_fields(self, tree: ast.AST) -> None:
        stores = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load) \
                    and getattr(node.value, "is_self", False):
                stores.append((node, None))
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Attribute) \
                    and getattr(node.target.value, "is_self", False):
                stores.append((node.target, node.annotation))
        for node, annotation in stores:
            method: FuncInfo = node.value.method              # type: ignore[attr-defined]
            cls = method.cls
            assert cls is not None
            if isinstance(node.ctx, ast.Del) and has_hook(cls, "__delattr__"):
                continue
            if isinstance(node.ctx, ast.Del):
                raise self.fail("deleting attributes is not supported", node, cls)
            if has_hook(cls, "__setattr__") and not getattr(node, "forced", False):
                continue
            if method.kind == "classmethod":
                if cls.lookup(node.attr) is None:
                    self.late_attribute(cls, node.attr, node)
                continue
            info = self.field(cls, node.attr, node)
            if info is not None and annotation is not None:
                info.annotation = annotation                  # type: ignore[attr-defined]
                info.annotation_scope = method.scope          # type: ignore[attr-defined]

    def field(self, cls: ClassInfo, name: str, node: ast.AST) -> Optional[VarInfo]:
        """The field ``name`` of ``cls``, declared in the right class on first use.

        None when assigning it means something else (a property, or an attribute
        of the runtime base class).
        """
        found = cls.lookup(name)
        if found is not None and found[1] == "field":
            return found[2]
        if found is not None and found[1] == "property":
            return None
        if found is not None and found[1] == "method" and name in cls.methods:
            raise self.fail(f"'{name}' is both a method and an attribute of '{cls.name}'",
                            node, cls, "give the attribute another name")
        for stub in cls.stub_bases():
            if find_stub_attr(stub, name):
                return None
            method = find_stub_method(stub, name)
            if method is not None:
                raise self.fail(f"'{name}' is both a method of '{stub.name}' and an attribute",
                                node, cls)
        home, first_value = cls, None
        for c in cls.mro:                                     # the last hit is the topmost
            if not c.is_stub and not c.is_protocol:
                if name in c.class_attrs:
                    home, first_value = c, c.class_attrs[name]
                elif name in c.decls:                         # type: ignore[attr-defined]
                    home, first_value = c, first_value
        info = VarInfo(name, cpp_ident(name), "field", Var(), home, node,
                       init_from_classattr=first_value)
        info.bindings = []                                    # type: ignore[attr-defined]
        home.fields[name] = info
        for c in [home, *home.all_subclasses()]:              # both exist as C++ members
            if name in c.class_attrs:
                c.class_attrs[name].cpp_name = cpp_ident(f"{name}_default")
        for sub in home.all_subclasses():                     # one attribute, one field
            other = sub.fields.pop(name, None)
            if other is not None:
                info.merged = getattr(info, "merged", []) + [other]    # type: ignore[attr-defined]
        annotation = home.decls.get(name)                     # type: ignore[attr-defined]
        if annotation is not None:
            info.annotation = annotation                      # type: ignore[attr-defined]
            info.annotation_scope = home.scope                # type: ignore[attr-defined]
        return info

    def check_field_clashes(self) -> None:
        for cls in self.ordered:
            seen: dict[str, ClassInfo] = {}
            for c in cls.mro:
                if c.is_stub:
                    continue
                for name in c.fields:
                    if name in seen:
                        raise self.fail(f"attribute '{name}' is set in both '{seen[name].name}' "
                                        f"and '{c.name}'", None, cls,
                                        "give them a common base class that declares it")
                    seen[name] = c
                    if name in cls.methods:
                        raise self.fail(f"'{name}' is both a method and an attribute", None, cls)


# --------------------------------------------------------------------------
# Looking attributes up when subclasses may override them
# --------------------------------------------------------------------------
def signature(func: FuncInfo) -> tuple:
    """What two methods must share so that C++ can call one through the other."""
    return (func.kind in ("staticmethod", "classmethod"),
            tuple((p.kind, p.name if p.kind == "kwonly" else "",
                   ast.dump(p.default) if p.default is not None else "") for p in func.params))


def member(cls: ClassInfo, name: str) -> Optional[tuple[str, Any]]:
    """(kind, info) of an instance attribute, or ('dynamic', None) when the class of
    the object decides at run time in a way C++ virtual functions cannot express."""
    found = cls.lookup(name)
    for sub in cls.all_subclasses():
        if found is None:
            if sub.lookup(name) is not None:
                return ("dynamic", None)
            continue
        _, kind, info = found
        for own, table in (("field", sub.fields), ("method", sub.methods),
                           ("property", sub.properties), ("classattr", sub.class_attrs)):
            if name not in table:
                continue
            if own == kind and own in ("field", "classattr"):
                continue
            if kind == "field" and own == "classattr":
                continue                                      # first value, see init_from_classattr
            if own != kind:
                return ("dynamic", None)
            if own == "method" and (signature(table[name]) != signature(info)
                                    or info.kind in ("staticmethod", "classmethod")):
                return ("dynamic", None)
    return None if found is None else (found[1], found[2])
