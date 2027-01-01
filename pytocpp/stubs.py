"""Loading of the runtime description in pytocpp/stubs/*.pyi (DESIGN.md section 6)."""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Optional, Union

from .errors import TranslateError
from .model import Special, StubClass, StubFunc, StubModule, StubParam
from .names import cpp_ident
from .types import (
    ANY, BOOL, FLOAT, INT, NONE, STR, Con, FixedVar, FuncT, InstT, Type, TypeLike, Var, type_of,
)

STUB_DIR = Path(__file__).resolve().parent / "stubs"

# Names inference handles itself.  They need no runtime header.
SPECIAL_MEMBERS: dict[str, str] = {
    "typing": """Any AnyStr Annotated Callable ClassVar Collection Container Counter DefaultDict Deque
        Dict Final FrozenSet Generator Generic Hashable Iterable Iterator List Literal
        LiteralString Mapping MutableMapping MutableSequence MutableSet NamedTuple Never NewType
        NoReturn Optional OrderedDict ParamSpec Protocol Reversible Self Sequence Set Sized
        SupportsFloat SupportsInt Text Tuple Type TypeAlias TypeGuard TypeVar Union TYPE_CHECKING
        cast final overload override runtime_checkable AbstractSet KeysView ValuesView ItemsView
        ChainMap Concatenate Required TypeVarTuple Unpack SupportsAbs SupportsIndex SupportsBytes
        BinaryIO ByteString IO TextIO
        AsyncContextManager AsyncGenerator AsyncIterable AsyncIterator Awaitable ContextManager Coroutine NotRequired
        ReadOnly Pattern Match MappingView TypedDict""",
    "collections.abc": """AsyncGenerator AsyncIterable AsyncIterator Awaitable Coroutine Buffer ByteString Callable Collection Container Generator Hashable ItemsView Iterable
        Iterator KeysView Mapping MappingView MutableMapping MutableSequence MutableSet Reversible
        Sequence Set Sized ValuesView""",
    "abc": "ABC ABCMeta abstractmethod",
    "dataclasses": "dataclass field fields replace asdict astuple is_dataclass KW_ONLY",
    "__future__": "annotations division print_function",
    "contextlib": "contextmanager",
    "functools": "cache lru_cache wraps total_ordering cached_property singledispatch singledispatchmethod",
    "collections": "namedtuple",
}
SPECIAL_MEMBERS["typing_extensions"] = SPECIAL_MEMBERS["typing"]


class StubRegistry:
    """All stub modules, loaded on demand.  One registry per translated program."""

    def __init__(self, directory: Path = STUB_DIR):
        self.directory = directory
        self._modules: dict[str, Optional[StubModule]] = {}
        self._base_arg_memo: dict = {}
        self.builtins: StubModule = self._require("builtins")

    def _require(self, name: str) -> StubModule:
        module = self.module(name)
        if module is None:
            raise TranslateError(f"the runtime description {name}.pyi is missing",
                                 path=str(self.directory))
        return module

    def module(self, name: str) -> Optional[StubModule]:
        if name in self._modules:
            return self._modules[name]
        path = self.directory / f"{name}.pyi"
        specials = SPECIAL_MEMBERS.get(name)
        if not path.exists() and specials is None:
            self._modules[name] = None
            return None
        module = StubModule(name)
        self._modules[name] = module
        if path.exists():
            _StubParser(self, module, path).parse()
        for member in (specials or "").split():
            module.specials[member] = Special(name.replace("typing_extensions", "typing"), member)
        return module

    def has_runtime(self, name: str) -> bool:
        return (self.directory / f"{name}.pyi").exists()

    def cls(self, name: str) -> StubClass:
        return self.builtins.classes[name]

    def con(self, name: str, *args: Var) -> Con:
        return Con(self.cls(name), args)

    # -- generic base classes ----------------------------------------------
    def base_args(self, t: Con, base: StubClass) -> Optional[tuple[Var, ...]]:
        """``defaultdict[K, V]`` seen as ``dict`` is (K, V); Counter[T] is (T, int)."""
        if t.cls is base:
            return t.args
        key = (tuple(id(a) for a in t.args), id(t.cls), id(base))
        found = self._base_arg_memo.get(key)
        if found is None:
            found = (t, self._walk_bases(t.cls, t.args, base))   # keeps ids alive
            self._base_arg_memo[key] = found
        return found[1]

    def _walk_bases(self, cls: StubClass, args, base: StubClass):
        env = dict(zip(cls.type_params, args))
        for expr in cls.base_exprs:
            parent, exprs = _split_base(expr, cls)
            if parent is None:
                continue
            parent_args = tuple(_base_slot(e, env) for e in exprs)
            if parent is base:
                return parent_args
            found = self._walk_bases(parent, parent_args, base)
            if found is not None:
                return found
        return None


_SCALARS: dict[str, Type] = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR,
                             "None": NONE, "Any": ANY}


def _base_slot(expr: ast.expr, env: dict[str, Var]) -> Var:
    if isinstance(expr, ast.Name) and expr.id in env:
        return env[expr.id]
    if isinstance(expr, ast.Name) and expr.id in _SCALARS:
        return FixedVar(_SCALARS[expr.id])
    return Var(ANY)


def _split_base(expr: ast.expr, cls: StubClass):
    """(StubClass, argument expressions) of one base-class expression."""
    exprs: list[ast.expr] = []
    if isinstance(expr, ast.Subscript):
        inner = expr.slice
        exprs = list(inner.elts) if isinstance(inner, ast.Tuple) else [inner]
        expr = expr.value
    name = expr.id if isinstance(expr, ast.Name) else None
    return cls.scope.get(name), exprs    # type: ignore[attr-defined]


def is_type_var(name: str) -> bool:
    return len(name) == 1 and name.isupper()


class _StubParser:
    def __init__(self, registry: StubRegistry, module: StubModule, path: Path):
        self.registry = registry
        self.module = module
        self.path = path
        # class names visible in annotations of this file
        self.scope: dict[str, StubClass] = {}
        if module.name != "builtins":
            self.scope.update(registry.builtins.classes)
        module.scope = self.scope                         # type: ignore[attr-defined]

    def fail(self, message: str, node: ast.AST) -> TranslateError:
        return TranslateError(message, node, str(self.path))

    def parse(self) -> None:
        tree = ast.parse(self.path.read_text(encoding="utf-8"), str(self.path))
        for node in tree.body:
            self.statement(node)

    def namespace(self) -> str:
        if self.module.name == "builtins":
            return "py"
        return "py::" + cpp_ident(self.module.name.replace(".", "_"))

    def statement(self, node: ast.stmt) -> None:
        if isinstance(node, ast.ImportFrom):
            if node.module == "_pytocpp" or node.module in SPECIAL_MEMBERS:
                return
            other = self.registry.module(node.module or "")
            if other and node.names[0].name == "*":           # pygame has the names of pygame.locals
                self.module.values.update(other.values)
                self.module.classes.update(other.classes)
                self.scope.update(other.classes)
            for alias in node.names:
                if other and alias.name in other.classes:
                    self.scope[alias.asname or alias.name] = other.classes[alias.name]
        elif isinstance(node, ast.FunctionDef):
            f = self.function(node, None)
            self.module.functions.setdefault(node.name, []).append(f)
        elif isinstance(node, ast.ClassDef):
            self.klass(node)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            self.module.values[node.target.id] = node.annotation
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
            target = node.targets[0]
            if isinstance(target, ast.Name) and node.value.id in self.scope:
                self.module.classes[target.id] = self.scope[node.value.id]
                self.scope[target.id] = self.scope[node.value.id]
        elif isinstance(node, (ast.Import, ast.Pass)) or (
                isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
            pass
        else:
            raise self.fail("unexpected statement in a stub file", node)

    # -- decorators ----------------------------------------------------------
    def decorators(self, nodes: list[ast.expr]) -> dict[str, object]:
        found: dict[str, object] = {}
        for d in nodes:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Name):
                found[d.func.id] = [a.value for a in d.args if isinstance(a, ast.Constant)]
            elif isinstance(d, ast.Name):
                found[d.id] = True
        return found

    def function(self, node: ast.FunctionDef, cls: Optional[StubClass]) -> StubFunc:
        deco = self.decorators(node.decorator_list)
        args = node.args
        params: list[StubParam] = []
        positional = args.posonlyargs + args.args
        defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
        for a, d in zip(positional, defaults):
            params.append(StubParam(a.arg, "pos", a.annotation, d))
        if args.vararg:
            params.append(StubParam(args.vararg.arg, "vararg", args.vararg.annotation))
        for a, d in zip(args.kwonlyargs, args.kw_defaults):
            params.append(StubParam(a.arg, "kwonly", a.annotation, d))
        if args.kwarg:
            params.append(StubParam(args.kwarg.arg, "kwarg", args.kwarg.annotation))
        static = "staticmethod" in deco or "classmethod" in deco
        if cls is not None and "staticmethod" not in deco:
            params = params[1:]
        if "cpp" in deco:
            cpp = deco["cpp"][0]                                   # type: ignore[index]
        elif cls is None:
            cpp = f"{self.namespace()}::{cpp_ident(node.name)}"
        elif static and not cls.type_params:                       # date.fromisoformat(...)
            cpp = f"{cls.cpp}::{cpp_ident(node.name)}"
        else:
            cpp = cpp_ident(node.name)
        used = _type_vars(node, self.scope)
        own = tuple(v for v in used if cls is None or v not in cls.type_params)
        spreads = deco.get("spreads")
        return StubFunc(
            name=node.name, cpp=cpp, params=params, ret=node.returns, type_vars=own,
            pure="pure" in deco, is_property="prop" in deco or "property" in deco,
            is_static=static, cls=cls, module=self.module,
            shown=_first(deco.get("shown")) or node.name,
            expands=_first(deco.get("expands")), expands_items=_first(deco.get("expands_items")),
            spreads=tuple(spreads) if isinstance(spreads, list) else None,
            settable="settable" in deco,
        )

    def klass(self, node: ast.ClassDef) -> None:
        deco = self.decorators(node.decorator_list)
        name = node.name
        cls = StubClass(name=name, cpp=f"{self.namespace()}::{cpp_ident(name)}",
                        module=self.module.name)
        if "cpp" in deco:
            cls.cpp = deco["cpp"][0]                               # type: ignore[index]
        cls.nullable = "not_nullable" not in deco
        cls.covariant = "covariant" in deco
        cls.is_object = name == "object" and self.module.name == "builtins"
        cls.scope = self.scope                            # type: ignore[attr-defined]
        cls._base_args = self.registry.base_args          # type: ignore[attr-defined]
        params: list[str] = []
        parents: list[StubClass] = []
        for expr in node.bases:
            if isinstance(expr, ast.Subscript):
                for v in _type_vars(expr.slice, self.scope):
                    if v not in params:
                        params.append(v)
            base_name = expr.value if isinstance(expr, ast.Subscript) else expr
            if isinstance(base_name, ast.Name) and base_name.id == "Generic":
                continue
            cls.base_exprs.append(expr)
            parent, _ = _split_base(expr, cls)
            if parent is None:
                raise self.fail(f"unknown base class {ast.unparse(expr)}", expr)
            parents.append(parent)
        cls.type_params = tuple(params)
        root = self.scope.get("object")
        if not parents and root is not None and not cls.is_object:
            parents.append(root)
        cls.mro = [cls]
        for parent in parents:
            cls.mro += [c for c in parent.mro if c not in cls.mro and not c.is_object]
        if root is not None and not cls.is_object:
            cls.mro.append(root)
        cls.is_exception = any(c.name == "BaseException" for c in cls.mro)
        cls.is_ref = "ref" in deco or cls.is_exception
        cls.elementwise = "elementwise" in deco
        cls.subclassable = "subclassable" in deco or cls.is_exception
        cls.is_open = "open" in deco
        self.scope[name] = cls
        self.module.classes[name] = cls
        for item in node.body:
            if isinstance(item, ast.FunctionDef):
                cls.methods.setdefault(item.name, []).append(self.function(item, cls))
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                cls.attrs[item.target.id] = item.annotation
            elif isinstance(item, (ast.Pass, ast.Expr)):
                pass
            else:
                raise self.fail("unexpected statement in a stub class", item)


def _first(value: object) -> Optional[str]:
    return value[0] if isinstance(value, list) and value else None


def _type_vars(node: Union[ast.AST], scope: dict[str, StubClass]) -> tuple[str, ...]:
    out: list[str] = []
    nodes: list[ast.AST] = []
    if isinstance(node, ast.FunctionDef):
        every = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        every += [a for a in (node.args.vararg, node.args.kwarg) if a]
        nodes = [a.annotation for a in every if a.annotation] + ([node.returns] if node.returns else [])
    else:
        nodes = [node]
    for root in nodes:
        for n in ast.walk(root):
            if isinstance(n, ast.Name) and is_type_var(n.id) and n.id not in scope and n.id not in out:
                out.append(n.id)
    return tuple(out)


def is_callable(t: TypeLike) -> bool:
    """Can a value of this type be called?"""
    t = type_of(t)
    if isinstance(t, InstT):
        return t.cls.find_method("__call__") is not None
    if isinstance(t, Con):
        return find_stub_method(t.cls, "__call__") is not None
    return t is ANY or isinstance(t, FuncT)


def find_stub_method(cls: StubClass, name: str) -> Optional[tuple[StubClass, list[StubFunc]]]:
    for c in cls.mro:
        if name in c.methods:
            return c, c.methods[name]
    return None


def find_stub_attr(cls: StubClass, name: str) -> Optional[tuple[StubClass, ast.expr]]:
    for c in cls.mro:
        if name in c.attrs:
            return c, c.attrs[name]
    return None
