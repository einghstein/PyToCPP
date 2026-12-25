"""Which expressions can observe each other.

C++ does not order operands and arguments; Python goes left to right.  Codegen
uses these summaries to decide when a temporary is needed to keep that order.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Iterable, Optional

from ..infer.purity import grows_in_place
from ..model import ClassInfo, FuncInfo, Program, PropertyInfo, StubFunc, VarInfo
from ..types import ANY, BOOL, FLOAT, INT, NONE, STR, Con, FuncT, InstT, TupleT, Var

_NOTHING: frozenset = frozenset()
_VALUES = (INT, FLOAT, BOOL, STR, NONE)
# Runtime functions without effects of their own (their arguments may have some).
_HARMLESS = frozenset("""abs all any ascii bin chr dict divmod enumerate filter float format
frozenset hash hex id int len list map max min oct ord pow range repr reversed round set
sorted str sum tuple zip bool isinstance issubclass type callable hasattr getattr super
copy count find index get items keys values join split""".split())


_PLACES = (ast.Name, ast.Attribute, ast.Subscript, ast.Starred, ast.NamedExpr)
# Special methods by what calls them.
_LIFE = frozenset(("__init__", "__new__", "__post_init__", "__del__", "__init_subclass__"))
_SHOWING = frozenset(("__str__", "__repr__", "__format__"))
_COMPARING = frozenset("__eq__ __ne__ __lt__ __le__ __gt__ __ge__ __contains__ __hash__ __iter__ __len__ "
                       "__getitem__ __next__".split())
_FINDING = frozenset("__getitem__ __missing__ __hash__ __eq__ __index__".split())
_COUNTING = _COMPARING | frozenset(
    f"__{kind}{name}__" for name in "add sub mul truediv floordiv mod pow matmul and or xor lshift rshift "
    "divmod".split() for kind in ("", "r")) | {"__neg__", "__pos__", "__invert__", "__bool__"}


# Methods of containers that take nothing out.
_GROWS = frozenset("append appendleft add extend insert setdefault heappush print".split())


def _is_nested(t: object) -> bool:
    """A container of containers: taking one out may drop it."""
    return isinstance(t, Con) and any(isinstance(a.type, (Con, TupleT)) for a in t.args)


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _may_be_object(t: object) -> bool:
    """Can a value of this type be, or contain, an object of a class of the program?"""
    if isinstance(t, Var):
        t = t.type
    if t is ANY or isinstance(t, InstT):
        return True
    if isinstance(t, TupleT):
        return any(_may_be_object(e) for e in t.elems)
    return isinstance(t, Con) and any(_may_be_object(a) for a in t.args)


@dataclass(frozen=True)
class Effects:
    reads: bool = False                 # depends on state others may change
    writes: bool = False                # may change state (or do I/O)
    frees: bool = False                 # may drop objects: replace or shrink something else
                                        # than numbers and strings
    assigns: frozenset = _NOTHING       # local variables bound by `:=`
    uses: frozenset = _NOTHING          # local variables read

    def __or__(self, other: "Effects") -> "Effects":
        return Effects(self.reads or other.reads, self.writes or other.writes,
                       self.frees or other.frees,
                       self.assigns | other.assigns, self.uses | other.uses)

    def conflicts(self, other: "Effects") -> bool:
        """Would swapping the two evaluations be observable?"""
        return ((self.writes and (other.reads or other.writes))
                or (other.writes and self.reads)
                or bool(self.assigns & (other.uses | other.assigns))
                or bool(other.assigns & self.uses))

    def disturbed_by(self, other: "Effects", ty: object = None) -> bool:
        """Can ``other`` replace what this expression (of type ``ty``) has just found?"""
        changes = other.writes if ty is None or ty in _VALUES else other.frees
        return changes and self.reads or bool(other.assigns & self.uses)


NONE_ = Effects()
READS = Effects(reads=True)
WRITES = Effects(reads=True, writes=True, frees=True)
CHANGES = Effects(reads=True, writes=True)


class EffectAnalysis:
    def __init__(self, program: Optional[Program] = None) -> None:
        self._memo: dict[int, tuple[ast.AST, Effects]] = {}    # with the node: a freed one gives its id away
        self._quiet_memo: dict[FuncInfo, bool] = {}
        self._program = program
        self._loud: Optional[set[str]] = None   # see _hidden_calls()
        self._freeing: set[FuncInfo] = set()    # see _find_freeing()
        self.threads = getattr(program, "uses_threads", False)
        self.mutable: set[VarInfo] = set()      # fields assigned outside __init__
        self.dynamic: set[str] = set()          # attributes reached by name

    def of(self, node: ast.AST) -> Effects:
        if self._loud is None:
            self._find_loud()
        found = self._memo.get(id(node))
        if found is None:
            found = self._memo[id(node)] = (node, self._compute(node))
        return found[1]

    def lent(self, node: ast.AST) -> Effects:
        """``of(node)`` if the C++ expression is a reference to a variable or an element.

        Nothing if the value belongs to the expression itself, like the result of a call.
        """
        if isinstance(node, ast.IfExp):
            return self.lent(node.body) | self.lent(node.orelse)
        if isinstance(node, ast.BoolOp):
            return self._children(node)
        if isinstance(node, ast.Attribute) and not isinstance(getattr(node, "sym", None), VarInfo):
            return NONE_                                      # a property, or found by name
        if isinstance(node, ast.Subscript) and (
                getattr(node, "op_call", None) is not None or isinstance(node.slice, ast.Slice)
                or getattr(node.value, "ty", None) in (ANY, STR)):
            return NONE_
        return self.of(node) if isinstance(node, _PLACES) else NONE_

    def quiet(self, func: FuncInfo) -> bool:
        return not self._func(func).writes

    def holds_itself(self, func: FuncInfo) -> bool:
        """Does this method keep its object alive by itself while it runs?

        Those that the runtime calls (operators, `with`, str(), ...) and properties do;
        for the others it is up to the caller, who mostly knows that it is not needed.
        """
        if func.cls is None or func.kind not in ("method", "property", "setter") \
                or func.is_generator or not self.frees(func):
            return False
        if func.kind != "method":
            return True
        return _is_dunder(func.name) and func.name not in _LIFE

    def frees(self, func: FuncInfo) -> bool:
        """May this method drop the last reference to its own object while it runs?

        In a program with threads another one may do that at any time.
        """
        if self._loud is None:
            self._find_loud()
        return not func.is_generator and (self.threads or func in self._freeing)

    def _find_freeing(self) -> None:
        callers: dict[FuncInfo, set[FuncInfo]] = {}
        todo = []
        for func in getattr(self._program, "functions", []):
            look = _Freeing(self, func)
            for callee in look.callees:
                callers.setdefault(callee, set()).add(func)
            if look.found:
                todo.append(func)
        while todo:
            func = todo.pop()
            if func not in self._freeing:
                self._freeing.add(func)
                todo.extend(callers.get(func, ()))

    # -- methods that operators and builtins call --------------------------
    def _find_loud(self) -> None:
        """The special methods and properties of the program that change something.

        `str(x)` or `x + y` on a value of unknown class may run one of them.
        """
        self._loud = set()
        hidden = [f for c in getattr(self._program, "classes", []) if not c.is_stub
                  for f in (*(m for n, m in c.methods.items() if _is_dunder(n) and n not in _LIFE),
                            *(p.getter for p in c.properties.values()))]
        found = None
        while found != self._loud:              # str(x) in a __str__ needs the others
            found = set(self._loud)
            self._memo.clear()
            self._quiet_memo.clear()
            self._loud |= {f.name for f in hidden if f.name not in found and not self.quiet(f)}
        self._find_freeing()
        self._memo.clear()
        self._quiet_memo.clear()

    def _hidden_calls(self, values: Iterable[object], names: Optional[frozenset] = None) -> Effects:
        """Could an operation on ``values`` run a special method that changes something?"""
        loud = self._loud if names is None else self._loud and self._loud & names
        return WRITES if loud and any(_may_be_object(getattr(v, "ty", None)) for v in values) else NONE_

    def _children(self, node: ast.AST) -> Effects:
        out = NONE_
        for child in ast.iter_child_nodes(node):
            out |= self.of(child)
        return out

    def _func(self, func: object) -> Effects:
        if getattr(func, "pure", False) or isinstance(func, FuncInfo) and self._quiet(func):
            return READS
        return WRITES if not isinstance(func, FuncInfo) or func in self._freeing else CHANGES

    def inside(self, node: ast.Call) -> Effects:
        """What a function of the runtime may do by calling back into the program."""
        values = [*node.args, *(k.value for k in node.keywords)]
        stub = getattr(node.call, "stub", None) or getattr(node.call, "target", None)
        if self.threads and not getattr(stub, "pure", False) or any(self.runs_user_code(v) for v in values):
            return WRITES
        return self._hidden_calls(values)

    def shows(self, value: ast.expr) -> bool:
        """Can turning this into text change something?"""
        return self._hidden_calls([value], _SHOWING).writes

    # -- user functions ----------------------------------------------------
    def _quiet(self, func: FuncInfo) -> bool:
        """Does calling this change nothing its caller could see?

        Goes beyond ``FuncInfo.pure``: a constructor may fill in the new object.
        """
        found = self._quiet_memo.get(func)
        if found is None:
            self._quiet_memo[func] = False      # while in progress: assume the worst
            found = self._quiet_memo[func] = self._is_quiet(func)
        return found

    def _is_quiet(self, func: FuncInfo) -> bool:
        if func.is_generator or func.cache or func.generated or func.decorated_as is not None \
                or isinstance(func.node, ast.Lambda):
            return False
        if func.is_overridden and func.cls is not None and func.name != "__init__":
            others = [c.methods[func.name] for c in func.cls.all_subclasses()
                      if func.name in c.methods]
            if not all(self._quiet(o) for o in others):
                return False
        return all(self._quiet_statement(s, func) for s in func.body)

    def _quiet_statement(self, node: ast.stmt, func: FuncInfo) -> bool:
        if isinstance(node, ast.Pass):
            return True
        if isinstance(node, (ast.Break, ast.Continue)):
            return True
        if isinstance(node, ast.Expr) and self._fills_own(node.value, func):
            return not any(self.of(a).writes for a in node.value.args)     # type: ignore
        if isinstance(node, (ast.Return, ast.Expr)):
            return node.value is None or not self.of(node.value).writes
        if isinstance(node, (ast.For, ast.While)):
            head = node.iter if isinstance(node, ast.For) else node.test
            if isinstance(node, ast.For) and (not self._own_target(node.target, func)
                                              or self.runs_user_code(node.iter)):
                return False
            return not self.of(head).writes and all(
                self._quiet_statement(s, func) for s in [*node.body, *node.orelse])
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if grows_in_place(node) and not self._own_container(node.target, func):
                return False
            return (
                node.value is None or not self.of(node.value).writes) and all(
                self._own_target(t, func) for t in targets)
        if isinstance(node, ast.If):
            return not self.of(node.test).writes and all(
                self._quiet_statement(s, func) for s in [*node.body, *node.orelse])
        return False

    def _fills_own(self, node: ast.expr, func: FuncInfo) -> bool:
        """`out.append(x)` on a list that the function has made itself."""
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and getattr(getattr(node, "call", None), "kind", "") == "stub_method" and not node.keywords \
            and node.func.attr in ("append", "add", "extend", "insert", "update", "sort", "reverse") \
            and not any(self.runs_user_code(a) for a in node.args) \
            and self._own_container(node.func.value, func)

    def _own_container(self, node: ast.expr, func: FuncInfo) -> bool:
        info = getattr(node, "sym", None)
        if not isinstance(node, ast.Name) or not isinstance(info, VarInfo) \
                or info.owner is not func or info.kind != "local" or info.captured:
            return False
        made = [n.value for n in ast.walk(func.node) if isinstance(n, (ast.Assign, ast.AnnAssign))
                for t in (n.targets if isinstance(n, ast.Assign) else [n.target])
                if isinstance(t, ast.Name) and t.id == node.id]
        grown = sum(isinstance(n, ast.AugAssign) and getattr(n.target, "sym", None) is info
                    for n in ast.walk(func.node))
        return len(made) + grown == info.assign_count and all(isinstance(
            v, (ast.List, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp)) for v in made)

    def _own_target(self, target: ast.expr, func: FuncInfo) -> bool:
        """Is this a local variable, or a field of the object under construction?"""
        if isinstance(target, (ast.Tuple, ast.List)):
            return all(self._own_target(t, func) for t in target.elts)
        info = getattr(target, "sym", None)
        if isinstance(target, ast.Name):
            return isinstance(info, VarInfo) and info.owner is func
        return (func.name in ("__init__", "__post_init__") and isinstance(target, ast.Attribute)
                and getattr(target.value, "is_self", False)
                and isinstance(info, VarInfo) and info.kind == "field")

    def _compute(self, node: ast.AST) -> Effects:
        if isinstance(node, (ast.Constant, ast.Lambda, ast.expr_context, ast.operator)):
            return NONE_
        if isinstance(node, ast.Name):
            return self._name(node)
        if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Await)):
            return WRITES | self._children(node)
        if isinstance(node, ast.NamedExpr):
            info = getattr(node.target, "sym", None)
            return self.of(node.value) | Effects(assigns=frozenset([info]))
        if isinstance(node, ast.Attribute):
            return self._attribute(node)
        if isinstance(node, ast.Call):
            return self._call(node)
        out = self._children(node)
        if isinstance(node, ast.Subscript):
            base = getattr(getattr(node.value, "ty", None), "cls", None)
            out |= WRITES if getattr(base, "name", "") == "defaultdict" else READS
            out |= self._hidden_calls([node.value, node.slice], _FINDING)
        for one in [getattr(node, "op_call", None), *(getattr(node, "op_calls", None) or [])]:
            func = getattr(one, "func", None)
            if func is not None:
                out |= self._func(func)
        if isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Compare)):
            operands = [c for c in ast.iter_child_nodes(node) if isinstance(c, ast.expr)]
            if any(getattr(c, "ty", None) not in _VALUES for c in operands):
                out |= READS | self._hidden_calls(operands, _COMPARING if isinstance(node, ast.Compare)
                                                  else _COUNTING)
        elif isinstance(node, ast.FormattedValue):
            out |= self._hidden_calls([node.value], _SHOWING)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            out |= READS
        return out

    def _name(self, node: ast.Name) -> Effects:
        info = getattr(node, "sym", None)
        if not isinstance(info, VarInfo):
            return NONE_
        if info.kind in ("local", "param"):
            shared = (info.captured or info.needs_cell) and info.assign_count > 1
            return Effects(reads=shared, uses=frozenset([info]))
        return Effects(reads=info.assign_count > 1, uses=frozenset([info]))

    def _attribute(self, node: ast.Attribute) -> Effects:
        out = self.of(node.value)
        sym = getattr(node, "sym", None)
        if isinstance(sym, PropertyInfo):
            return out | self._func(sym.getter)
        if isinstance(sym, VarInfo) and sym.kind == "field":
            fixed = sym not in self.mutable and sym.name not in self.dynamic and not sym.inherits
            return out if fixed else out | READS
        if isinstance(sym, VarInfo) and sym.assign_count <= 1:
            return out
        if getattr(node, "access", None) in ("method", "enum_member", "stubmethod", "super"):
            return out
        if getattr(node, "access", None) == "dynamic" and self._loud and (
                node.attr in self._loud or "__getattr__" in self._loud):
            return out | WRITES
        return out | READS

    def _call(self, node: ast.Call) -> Effects:
        out = NONE_
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            out |= self.of(arg)
        call = getattr(node, "call", None)
        if call is None:
            return WRITES | out | self.of(node.func)
        if call.recv is not None:
            out |= self.of(call.recv)
        target = call.target
        if call.kind == "ctor":
            init = target.constructor()
            if init is None or init.generated:                # @dataclass: defaults, __post_init__()
                parts = [self.of(p.default) for p in target.ctor_params() if p.default_factory]
                after = target.find_method("__post_init__") if init is not None else None
                for part in parts:
                    out |= part
                return out | (self._func(after) if after is not None else READS)
            return out | self._func(init)
        if isinstance(target, FuncInfo):
            return out | self._func(target)
        stub = target if isinstance(target, StubFunc) else call.stub
        if getattr(stub, "pure", False):
            return out | READS
        name = target if isinstance(target, str) else getattr(target, "name", "")
        if call.kind in ("stub_func", "stub_ctor", "stub_method", "special"):
            calls_back = any(self.runs_user_code(a) for a in node.args) or any(
                self.runs_user_code(k.value) for k in node.keywords)
            if name in _HARMLESS and not calls_back:
                values = [*node.args, *(k.value for k in node.keywords)]
                if call.recv is not None:
                    values.append(call.recv)
                return out | READS | self._hidden_calls(
                    values, _SHOWING if name in ("str", "repr", "format", "ascii", "join") else None)
        return WRITES | out

    def runs_user_code(self, arg: ast.AST) -> bool:
        if isinstance(arg, ast.Lambda):
            return self.of(arg.body).writes
        sym = getattr(arg, "sym", None)
        if isinstance(sym, FuncInfo):
            return not sym.pure
        ty = getattr(arg, "ty", None)
        if isinstance(ty, FuncT):
            return True
        cls = getattr(ty, "cls", None)
        # A generator runs its body when it is consumed.
        return getattr(cls, "name", "") == "Iterator" or (
            isinstance(ty, InstT) and ty.cls.find_method("__next__") is not None)


class _Freeing:
    """Can a function drop a reference that it has not taken itself?

    It can when it stores something else than a number or a string outside of its own
    variables, takes something out of a container, or calls what is not known.
    """

    def __init__(self, effects: EffectAnalysis, func: FuncInfo) -> None:
        self.effects = effects
        self.func = func
        self.callees: set[FuncInfo] = set()
        self.found = func.decorated_as is not None or func.cache or any(
            self._look(n) for body in [func.node.body] for part in (body if isinstance(body, list) else [body])
            for n in ast.walk(part))

    def _calls(self, func: Optional[FuncInfo]) -> bool:
        if func is None:
            return False
        self.callees.add(func)
        if func.cls is not None and func.is_overridden:
            self.callees.update(s.methods[func.name] for s in func.cls.all_subclasses()
                                if func.name in s.methods)
        return False

    def _look(self, node: ast.AST) -> bool:
        ctx = getattr(node, "ctx", None)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Delete, ast.Await)):
            return True
        for one in [getattr(node, "op_call", None), getattr(node, "load_call", None),
                    *(getattr(node, "op_calls", None) or [])]:
            self._calls(getattr(one, "func", None))
        if isinstance(node, ast.Name):
            info = getattr(node, "sym", None)
            mine = isinstance(info, VarInfo) and info.owner is self.func and not info.captured
            return isinstance(ctx, ast.Store) and not mine and not self._value(node)
        if isinstance(node, ast.Attribute):
            sym = getattr(node, "sym", None)
            if isinstance(sym, PropertyInfo):
                self._calls(sym.setter if isinstance(ctx, ast.Store) else sym.getter)
                return False
            if not isinstance(ctx, ast.Store):
                return getattr(node, "access", None) == "dynamic" and bool(self.effects._loud)
            making = self.func.name in ("__init__", "__post_init__") and getattr(node.value, "is_self", False)
            return not making and not self._value(node)
        if isinstance(node, ast.Subscript):
            return isinstance(ctx, ast.Store) and (
                getattr(node, "op_call", None) is None and not self._value(node)) \
                or bool(self.effects._hidden_calls([node.value, node.slice]).writes)
        if isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Compare, ast.FormattedValue)):
            return self.effects._hidden_calls(ast.iter_child_nodes(node)).writes
        if isinstance(node, (ast.With, ast.For, ast.comprehension)):
            sources = [i.context_expr for i in node.items] if isinstance(node, ast.With) else [node.iter]
            return any(isinstance(getattr(s, "ty", None), InstT) or getattr(s, "ty", None) is ANY
                       or isinstance(node, ast.With) and not self._stub(s) for s in sources)
        return isinstance(node, ast.Call) and self._call(node)

    @staticmethod
    def _stub(node: ast.expr) -> bool:
        return getattr(getattr(getattr(node, "ty", None), "cls", None), "is_stub", True)

    @staticmethod
    def _value(node: ast.expr) -> bool:
        """Is this a place for a number or a string, which own nothing?"""
        sym = getattr(node, "sym", None)
        if isinstance(sym, VarInfo):
            return sym.var.type in _VALUES
        base = getattr(getattr(node, "value", None), "ty", None)
        args = getattr(base, "args", ())
        return isinstance(base, Con) and bool(args) and args[-1].type in _VALUES

    def _call(self, node: ast.Call) -> bool:
        call = getattr(node, "call", None)
        target = getattr(call, "target", None)
        if call is None:
            return True
        if call.kind == "ctor" and isinstance(target, ClassInfo):
            self._calls(target.constructor())
            self._calls(target.find_method("__post_init__"))
            return False
        if isinstance(target, FuncInfo):
            self._calls(target)
            self.callees.update(call.targets or ())
            return target.decorated_as is not None \
                or call.kind == "method" and target.name in ("__init__", "__post_init__")
        if call.kind not in ("stub_func", "stub_ctor", "stub_method", "special"):
            return True
        values = [*node.args, *(k.value for k in node.keywords)]
        name = target if isinstance(target, str) else getattr(target, "name", "")
        if self.effects.inside(node).writes or call.kind == "special" and name not in _HARMLESS | {"print"}:
            return True
        stub = target if isinstance(target, StubFunc) else call.stub
        if getattr(stub, "pure", False) or name in _HARMLESS or name in _GROWS:
            return False
        if call.recv is not None:
            values.append(call.recv)
        return any(_may_be_object(getattr(v, "ty", None)) or _is_nested(getattr(v, "ty", None)) for v in values)


__all__ = ["CHANGES", "EffectAnalysis", "Effects", "READS", "WRITES", "NONE_"]
