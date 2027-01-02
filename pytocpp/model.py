"""The program model: what inference produces and what codegen consumes.

Inference (pytocpp/infer) builds a ``Program`` and annotates AST nodes in
place.  Codegen (pytocpp/codegen) only reads.  See docs/DESIGN.md section 4 for
the list of node annotations.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from .types import NONE, Con, FuncT, InstT, Type, Var


@dataclass
class Options:
    bigint: bool = False       # py::Int has unlimited size
    fast_float: bool = False   # int joined with float becomes float, not Any
    trust_annotations: bool = False    # `x: Frame` stays a Frame when a value of unknown type is stored


# --------------------------------------------------------------------------
# Variables, functions, classes, modules written by the user
# --------------------------------------------------------------------------
@dataclass(eq=False)
class VarInfo:
    """One Python variable: local, parameter, global, field or class attribute."""

    name: str
    cpp_name: str
    kind: str                       # 'local' 'param' 'global' 'field' 'classattr'
    var: Var
    owner: Any                      # FuncInfo | ModuleInfo | ClassInfo
    node: Optional[ast.AST] = None  # first definition, for error messages
    assign_count: int = 0           # binding sites (a parameter starts at 1)
    captured: bool = False          # read or written by a nested def / lambda
    needs_cell: bool = False        # captured by an escaping closure AND rebound
                                    # after capture: lives in a py::Cell<T>
    default: Optional[ast.expr] = None  # field/classattr initial value, if any
    remote: bool = False            # a global that a function or another module assigns: any call can change it
    # classattr only:
    overridden: bool = False        # a subclass redefines it -> virtual accessor
    # field only: also a class attribute of the same name gives its first value
    init_from_classattr: Optional["VarInfo"] = None
    # classattr only: `Sub.x = ...` gave the subclass an attribute of its own; until then
    # it shows the value of this attribute of a base class
    follows: Optional["VarInfo"] = None
    # The C++ member is a py::Inherited<T>: it shows another attribute until it is assigned.
    # Classattr: it follows one; field: the class attribute can change after the object exists
    inherits: bool = False
    is_handler: bool = False        # `except E as name`: visible in the handler only
    is_comp: bool = False           # loop variable of a comprehension


@dataclass(eq=False)
class ParamInfo:
    name: str
    kind: str                       # 'pos' 'vararg' 'kwonly' 'kwarg'
    info: VarInfo                   # info.var is the slot *inside* the function:
                                    # vararg -> tuple[T, ...], kwarg -> dict[str, T]
    default: Optional[ast.expr] = None
    # The default is not a plain constant: Python evaluates it once, when the
    # `def` runs, so codegen keeps it in a static / namespace variable.
    static_default: bool = False
    # dataclass fields only:
    default_factory: bool = False   # `default` is a synthesised call, run every time
    init: bool = True
    repr: bool = True
    compare: bool = True


@dataclass(eq=False)
class FuncInfo:
    name: str
    qualname: str
    cpp_name: str
    node: Union[ast.FunctionDef, ast.Lambda]
    module: "ModuleInfo"
    kind: str                       # 'function' 'nested' 'lambda' 'method'
                                    # 'staticmethod' 'classmethod' 'property' 'setter'
    cls: Optional["ClassInfo"] = None
    parent: Optional["FuncInfo"] = None
    params: list[ParamInfo] = field(default_factory=list)   # without self / cls
    self_name: Optional[str] = None      # usually 'self' (or 'cls')
    ret: Var = field(default_factory=Var)
    locals: dict[str, VarInfo] = field(default_factory=dict)  # includes params
    is_generator: bool = False
    is_coroutine: bool = False           # was `async def` (async_code.py)
    yield_var: Optional[Var] = None      # type of yielded values
    send_var: Optional[Var] = None       # type of `x = yield`, None if unused
    decorators: list[ast.expr] = field(default_factory=list)  # user decorators left
                                         # to apply, outermost first
    decorated_as: Optional[VarInfo] = None   # variable holding the decorated value
    cache: bool = False                  # @cache / @lru_cache
    is_contextmanager: bool = False
    is_abstract: bool = False
    escapes: bool = False                # nested/lambda: may outlive its parent call
    used_as_value: bool = False          # referenced other than as a direct callee
    is_recursive: bool = False           # nested: calls itself
    overrides: Optional["FuncInfo"] = None   # nearest base method with this name
    is_overridden: bool = False          # some subclass overrides it -> virtual
    pure: bool = False                   # no side effects: argument order is free
    captures: list[VarInfo] = field(default_factory=list)  # variables of outer functions
    captures_self: bool = False          # nested/lambda: uses the method's self
    captured_funcs: list["FuncInfo"] = field(default_factory=list)  # nested functions of
                                         # outer functions it refers to
    returns_not_implemented: bool = False   # some `return NotImplemented` (it adds
                                         # nothing to ``ret``)
    gen_return_var: Optional[Var] = None # generators: value of `return x`; ``ret`` is
                                         # always Iterator[yield_var]
    uses_cls: bool = False               # classmethod that uses `cls` as a value
    cloned_from: Optional["FuncInfo"] = None   # classmethod copied into a subclass
    wraps: Optional[ast.expr] = None     # argument of @functools.wraps
    cache_maxsize: Optional[ast.expr] = None
    falls_through: bool = True           # control can reach the end of the body
    generated: bool = False              # the __init__ that @dataclass writes: no body

    @property
    def body(self) -> list[ast.stmt]:
        if isinstance(self.node, ast.Lambda):
            return [ast.copy_location(ast.Return(self.node.body), self.node.body)]
        return self.node.body


VALUE_ENUMS = {"IntEnum": "int", "IntFlag": "int", "_IntMixinEnum": "int",
               "StrEnum": "str", "_StrMixinEnum": "str", "_StrClass": "str"}


@dataclass(eq=False)
class ClassInfo:
    name: str
    cpp_name: str
    node: ast.ClassDef
    module: "ModuleInfo"
    bases: list[Union["ClassInfo", "StubClass"]] = field(default_factory=list)
    mro: list[Union["ClassInfo", "StubClass"]] = field(default_factory=list)  # self first
    subclasses: list["ClassInfo"] = field(default_factory=list)               # direct
    fields: dict[str, VarInfo] = field(default_factory=dict)       # declared HERE only
    class_attrs: dict[str, VarInfo] = field(default_factory=dict)  # declared HERE only
    methods: dict[str, FuncInfo] = field(default_factory=dict)     # declared HERE only
    properties: dict[str, "PropertyInfo"] = field(default_factory=dict)
    is_dataclass: bool = False
    dataclass_opts: dict[str, bool] = field(default_factory=dict)  # frozen, order, eq...
    dataclass_fields: list[ParamInfo] = field(default_factory=list)  # with inherited ones
    stored_fields: list[ParamInfo] = field(default_factory=list)  # the same in the order of
    # the class body: keyword-only fields come last in the constructor alone
    is_enum: bool = False
    enum_members: list[tuple[str, ast.expr]] = field(default_factory=list)
    enum_value: Optional[Var] = None
    is_namedtuple: bool = False
    is_exception: bool = False
    is_abstract: bool = False
    virtual_bases: bool = False     # part of a multiple-inheritance hierarchy
    parent_func: Optional[FuncInfo] = None   # class defined inside a function
    parent_class: Optional["ClassInfo"] = None   # class defined inside a class
    nested: dict[str, "ClassInfo"] = field(default_factory=dict)
    qualname: str = ""              # 'Outer.Inner'
    is_protocol: bool = False
    total_ordering: bool = False    # @functools.total_ordering
    value_arity: Optional[int] = None   # parameters of as_func_type(); None: all
    is_stub = False
    is_object = False

    def lookup(self, name: str) -> Optional[tuple["ClassInfo", str, Any]]:
        """Find an attribute along the MRO: (class, kind, info).

        kind is 'property', 'method', 'field' or 'classattr'.
        """
        for c in self.mro:
            if c.is_stub:
                continue
            if name in c.properties:
                return c, "property", c.properties[name]
            if name in c.methods:
                return c, "method", c.methods[name]
            if name in c.fields:
                return c, "field", c.fields[name]
            if name in c.class_attrs:                         # an instance's own value wins
                home = next((b for b in self.mro if not b.is_stub and name in b.fields), None)
                if home is not None:
                    return home, "field", home.fields[name]
                return c, "classattr", c.class_attrs[name]
        return None

    @property
    def several_bases(self) -> bool:
        """Has it more than one C++ base class?"""
        return not self.is_enum and sum(not (b.is_stub and b.is_object) for b in self.bases) > 1

    def find_method(self, name: str) -> Optional[FuncInfo]:
        for c in self.mro:
            if not c.is_stub and name in c.methods:
                return c.methods[name]
        return None

    def own_constructor(self) -> Optional[FuncInfo]:
        """The __init__ this class defines, or the one that @dataclass writes for it."""
        if "__init__" in self.methods or not self.is_dataclass or not self.dataclass_opts.get("init", True):
            return self.methods.get("__init__")
        made: Optional[FuncInfo] = getattr(self, "_generated_init", None)
        if made is None:
            node = ast.FunctionDef("__init__", ast.arguments([], [], None, [], [], None, []), [], [], None)
            made = FuncInfo("__init__", f"{self.qualname}.__init__", "__init__",
                            ast.copy_location(node, self.node), self.module, "method", cls=self,
                            ret=Var(NONE), generated=True)
            self._generated_init = made
        made.params = [p for p in self.dataclass_fields if p.init]
        return made

    def constructor(self) -> Optional[FuncInfo]:
        """The __init__ that making an object calls; None for the runtime's own."""
        for c in self.mro:
            if not c.is_stub and (c.own_constructor() is not None or c.is_namedtuple):
                return c.own_constructor()
        return None

    @property
    def value_kind(self) -> Optional[str]:
        """"int" or "str" for an enum class whose members are also ints or strs."""
        for c in self.mro:
            if c.is_stub and c.module == "enum" and c.name in VALUE_ENUMS:
                return VALUE_ENUMS[c.name]
        return None

    @property
    def value_attr(self) -> str:
        """Where the value of value_kind is: in a member's `value`, or in the text of a `class Name(str)`."""
        return "value" if self.is_enum else "_str_value"

    @property
    def container(self) -> Optional[str]:
        """"list", "dict", "OrderedDict" or "defaultdict" for a class based on one; see container_classes.py."""
        return next((kind for c in self.mro if not c.is_stub
                     and (kind := getattr(c.node, "container", None)) is not None), None)

    def all_subclasses(self) -> list["ClassInfo"]:
        out: list[ClassInfo] = []
        for s in self.subclasses:
            if s not in out:
                out.append(s)
            out.extend(x for x in s.all_subclasses() if x not in out)
        return out

    def protocol_members(self) -> list[str]:
        """What isinstance(x, SomeProtocol) looks for."""
        own = [c for c in self.mro if not c.is_stub and c.is_protocol]
        return sorted({n for c in own for n in (*c.methods, *c.properties, *c.class_attrs, *c.fields,
                                                *getattr(c, "decls", ()))})

    def subclasses_add_fields(self) -> bool:
        """Has a dataclass below this one other fields?  asdict(x) depends on x then."""
        return any(c.stored_fields != self.stored_fields for c in self.all_subclasses() if c.is_dataclass)

    def ctor_params(self) -> list[ParamInfo]:
        for c in self.mro:
            if c.is_stub:
                continue
            if "__init__" in c.methods:
                return c.methods["__init__"].params
            if c.is_namedtuple or (c.is_dataclass and c.dataclass_opts.get("init", True)):
                return [p for p in c.dataclass_fields if p.init]
        return []

    def stub_bases(self) -> list["StubClass"]:
        """Runtime classes this class derives from, nearest first, without object."""
        return [c for c in self.mro if c.is_stub and not c.is_object]

    def as_func_type(self) -> Optional[FuncT]:
        """The class used as a value: a constructor function.

        It takes ``value_arity`` arguments (default: all positional parameters); the
        constructor fills in the rest.
        """
        params = self.ctor_params()
        least, most = self.ctor_arity()
        if self.is_enum or least > most:
            return None
        if not params and self.stub_bases() and self.find_method("__init__") is None:
            return None             # takes what the runtime base class takes
        if not hasattr(self, "_self_var"):
            self._self_var = Var(InstT(self))
        count = most if self.value_arity is None else self.value_arity
        return FuncT(tuple(p.info.var for p in params[:count]), self._self_var,
                     tuple(p.info.var for p in params[count:]), least)

    def ctor_arity(self) -> tuple[int, int]:
        """The least and most positional arguments the constructor takes; (1, 0) if it
        needs a keyword argument."""
        params = self.ctor_params()
        required = [p for p in params if p.default is None
                    and p.kind in ("pos", "kwonly")]
        if any(p.kind == "kwonly" for p in required):
            return 1, 0
        return len(required), sum(p.kind == "pos" for p in params)


@dataclass(eq=False)
class PropertyInfo:
    name: str
    getter: FuncInfo
    setter: Optional[FuncInfo] = None
    cached: bool = False            # functools.cached_property


@dataclass(eq=False)
class ModuleInfo:
    name: str                       # dotted Python name; the main script is its stem
    path: str
    tree: ast.Module
    cpp_namespace: str              # 'pkg::mod'
    is_main: bool = False
    source: str = ""
    is_package: bool = False
    globals: dict[str, VarInfo] = field(default_factory=dict)
    functions: dict[str, FuncInfo] = field(default_factory=dict)
    classes: dict[str, ClassInfo] = field(default_factory=dict)
    imports: list["ModuleInfo"] = field(default_factory=list)  # user modules, in order
    is_stub = False


class SharedField:
    """`x.left` for an x that is an A or a B: both have a field of that name and one type."""

    def __init__(self, parts: list[tuple[ClassInfo, VarInfo]]):
        self.parts = parts


@dataclass(eq=False)
class Program:
    main: ModuleInfo
    modules: list[ModuleInfo]                 # dependency order, main last
    options: Options
    classes: list[ClassInfo] = field(default_factory=list)   # bases before subclasses
    functions: list[FuncInfo] = field(default_factory=list)  # every one, also nested
    uses_threads: bool = False
    replaces_streams: bool = False          # it assigns to sys.stdout or sys.stderr
    attribute_facts: Any = None             # see codegen/attribute_order.py
    stub_modules: set[str] = field(default_factory=set)      # e.g. {'math', 'heapq'}
    dynamic_attrs: set[str] = field(default_factory=set)     # names read/written on Any
    open_attrs: dict[ClassInfo, set[str]] = field(default_factory=dict)   # by getattr, setattr
    dynamic_methods: set[str] = field(default_factory=set)   # names called on Any
    runtime_names: set[str] = field(default_factory=set)     # names the C++ runtime looks up itself
    reachable: set[ClassInfo] = field(default_factory=set)   # an Any can hold their objects (EngineBase.reach)
    listed_classes: set[ClassInfo] = field(default_factory=set)   # vars(x) is used on their objects
    class_reads: set[str] = field(default_factory=set)       # `type(x).name`
    value_classes: set[ClassInfo] = field(default_factory=set)    # held in variables: `kinds = [Cat, Dog]`
    value_reads: set[str] = field(default_factory=set)       # names of class attributes read from those
    class_stores: dict[str, set[ClassInfo]] = field(default_factory=dict)  # `type(x).name = `

    def has_value_enums(self, kind: str) -> bool:
        """Is there an enum class whose members are also of type int or str?"""
        return any(c.value_kind == kind for c in self.classes)

    def attrs_of(self, cls: ClassInfo) -> set[str]:
        """Names of attributes that objects of ``cls`` must offer at run time."""
        return self.dynamic_attrs | self.open_attrs.get(cls, set())

    def all_open_attrs(self) -> set[str]:
        return self.dynamic_attrs.union(*self.open_attrs.values())


# --------------------------------------------------------------------------
# The runtime library, described by pytocpp/stubs/*.pyi
# --------------------------------------------------------------------------
@dataclass(eq=False)
class StubParam:
    name: str
    kind: str                       # 'pos' 'vararg' 'kwonly' 'kwarg'
    ann: Optional[ast.expr]
    default: Optional[ast.expr] = None


@dataclass(eq=False)
class StubFunc:
    name: str
    cpp: str                        # 'py::heapq::heappush', or a bare method name
    params: list[StubParam]         # without self
    ret: Optional[ast.expr]
    type_vars: tuple[str, ...]      # function-level type variables
    pure: bool = False
    is_property: bool = False
    is_static: bool = False
    cls: Optional["StubClass"] = None
    module: Optional["StubModule"] = None
    expands: Optional[str] = None        # @expands: source of an equivalent lambda
    expands_items: Optional[str] = None  # @expands_items: same, `$` = each argument
    spreads: Optional[tuple[str, str]] = None   # @spreads(callable, tuple of args)
    shown: str = ""                 # @shown: what __name__ gives, when not the name
    settable: bool = False          # @settable: a property that set_<name>(value) stores


@dataclass(eq=False)
class StubClass:
    name: str
    cpp: str                        # 'py::List', 'py::threading::Lock', ...
    type_params: tuple[str, ...] = ()
    base_exprs: list[ast.expr] = field(default_factory=list)
    mro: list["StubClass"] = field(default_factory=list)
    methods: dict[str, list[StubFunc]] = field(default_factory=dict)  # overloads
    attrs: dict[str, ast.expr] = field(default_factory=dict)          # name -> type
    nullable: bool = True           # null handle means None
    covariant: bool = False         # immutable/lazy: py::Any converts per element
    subclassable: bool = False      # user classes may derive from it
    is_open: bool = False           # its attributes are found by name while the program runs
    is_exception: bool = False
    is_ref: bool = False            # plain Object subclass spelled py::Ref<cpp>
    is_object: bool = False         # the root class `object`
    elementwise: bool = False       # numpy's ndarray: slices are keys, comparing gives an array
    module: str = "builtins"
    static_attrs: set[str] = field(default_factory=set)
    is_stub = True
    is_enum = False

    def base_args(self, t: Con, base: "StubClass") -> Optional[tuple[Var, ...]]:
        """Type arguments of ``t`` seen as its base class ``base``."""
        resolver = getattr(self, "_base_args", None)
        if resolver is not None:
            return resolver(t, base)
        return t.args if len(t.args) == len(base.type_params) else None

    def as_func_type(self) -> Optional[FuncT]:
        return None                 # stub classes as values are dynamic


@dataclass(eq=False)
class StubModule:
    name: str
    functions: dict[str, list[StubFunc]] = field(default_factory=dict)
    classes: dict[str, StubClass] = field(default_factory=dict)
    values: dict[str, ast.expr] = field(default_factory=dict)   # math.pi: float
    specials: dict[str, "Special"] = field(default_factory=dict)  # known by name only
    is_stub = True


@dataclass(eq=False)
class StubValue:
    """A runtime module's variable: math.pi, sys.argv."""

    module: str
    name: str
    ann: ast.expr
    cpp: str


@dataclass(frozen=True)
class Special:
    """Something inference understands by name: typing.List, dataclasses.field..."""

    module: str
    name: str

    @property
    def full(self) -> str:
        return f"{self.module}.{self.name}"


DYNAMIC_CLASS = Special("", "a class held in a variable")   # isinstance(x, kinds), except errors


@dataclass(eq=False)
class TypeAlias:
    """`Vector = list[float]`, `T = TypeVar("T")`: exists for annotations only."""

    name: str
    expr: Optional[ast.expr]        # None: a type variable
    scope: Any = None


@dataclass(eq=False)
class OpCall:
    """An operator that calls a user dunder method.

    ``reflected``: the receiver is the RIGHT operand (`__radd__`, `x in obj`, a
    comparison answered by the right side).  ``func.name`` tells which method.
    """

    func: FuncInfo
    reflected: bool = False


@dataclass(eq=False)
class WithManager:
    """How one `with` item is entered and left.

    'user' (FuncInfo __enter__/__exit__), 'stub' (StubFunc), 'contextmanager'
    (enter = FuncInfo of the @contextmanager generator), 'dynamic'.
    """

    kind: str
    enter: Any = None
    exit: Any = None


# --------------------------------------------------------------------------
# Call binding, stored on ast.Call nodes as ``node.call``
# --------------------------------------------------------------------------
@dataclass(eq=False)
class BoundArg:
    """What one C++ parameter receives."""

    param: Any                              # ParamInfo | StubParam | None
    expr: Optional[ast.expr] = None         # the argument expression
    is_default: bool = False                # use param.default
    items: Optional[list[ast.expr]] = None  # vararg: positional items, may hold Starred
    kw_items: Optional[list[tuple[Optional[str], ast.expr]]] = None  # kwarg: None = **x
    target: Optional[Var] = None            # slot the value is converted to


class StarItem(ast.expr):
    """Item ``index`` of ``*source`` in a call of a runtime function with fixed parameters.

    The first one evaluates the source and checks how many items there are.  With the index
    REST it stands for a list of all items after the first.
    """

    REST = -1

    def __init__(self, source: ast.expr, index: int, first: Optional["StarItem"], least: int,
                 most: int, default: Optional[ast.expr], name: str) -> None:
        super().__init__()
        self._fields = ("source",) if first is None else ()
        self.source, self.index, self.first = source, index, first or self
        self.least, self.most, self.default, self.called = least, most, default, name
        self.first.parts = getattr(self.first, "parts", 0) + 1    # items made from this source
        self.kept, self.unused = "", 0                        # for codegen
        ast.copy_location(self, source)


@dataclass(eq=False)
class CallInfo:
    """How a call is dispatched.

    kind            target      meaning
    'func'          FuncInfo    module-level, nested or static function
    'method'        FuncInfo    (virtual) call on ``recv``
    'super'         FuncInfo    non-virtual call of a base implementation
    'super_stub'    StubFunc    super().__init__ into a runtime base class, or None
    'ctor'          ClassInfo   py::make<C>(...)
    'enum_ctor'     ClassInfo   Color(1)
    'value'         None        call a FuncT value held in node.func
    'stub_func'     StubFunc    runtime function
    'stub_method'   StubFunc    runtime method on ``recv``
    'stub_ctor'     StubClass   runtime class constructor; ``stub`` = chosen __init__
    'special'       str         builtin handled by name in codegen (see DESIGN.md)
    'dynamic'       None        call a py::Any held in node.func
    'dynamic_method' str        call a method by name on a py::Any ``recv``
    """

    kind: str
    target: Any = None
    args: list[BoundArg] = field(default_factory=list)  # one per parameter, in order
    recv: Optional[ast.expr] = None
    stub: Optional[StubFunc] = None
    type_args: dict[str, Var] = field(default_factory=dict)   # stub type variables
    star: bool = False         # stub vararg called with *xs: use C++ `f_star`
    spread: bool = False       # @spreads applied: typed Func + Tuple, not dynamic
    targets: list[FuncInfo] = field(default_factory=list)  # 'super' in multiple
                               # inheritance: every method it may reach


def _short_repr(self: Any) -> str:
    return f"<{type(self).__name__} {getattr(self, 'qualname', '') or getattr(self, 'name', '')}>"


for _cls in (VarInfo, ParamInfo, FuncInfo, ClassInfo, PropertyInfo, ModuleInfo, Program, StubFunc,
             StubClass, StubModule):
    _cls.__repr__ = _short_repr     # type: ignore[method-assign]

NodeType = Type
