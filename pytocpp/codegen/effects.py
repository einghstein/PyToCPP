"""Which expressions can observe each other.

C++ does not order operands and arguments; Python goes left to right.  Codegen
uses these summaries to decide when a temporary is needed to keep that order.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

from ..infer.purity import grows_in_place
from ..model import FuncInfo, PropertyInfo, StubFunc, VarInfo
from ..types import BOOL, FLOAT, FuncT, INT, NONE, STR, InstT

_NOTHING: frozenset = frozenset()
_VALUES = (INT, FLOAT, BOOL, STR, NONE)
# Runtime functions without effects of their own (their arguments may have some).
_HARMLESS = frozenset("""abs all any ascii bin chr dict divmod enumerate filter float format
frozenset hash hex id int len list map max min oct ord pow range repr reversed round set
sorted str sum tuple zip bool isinstance issubclass type callable hasattr getattr super
copy count find index get items keys values join split""".split())


@dataclass(frozen=True)
class Effects:
    reads: bool = False                 # depends on state others may change
    writes: bool = False                # may change state (or do I/O)
    assigns: frozenset = _NOTHING       # local variables bound by `:=`
    uses: frozenset = _NOTHING          # local variables read

    def __or__(self, other: "Effects") -> "Effects":
        return Effects(self.reads or other.reads, self.writes or other.writes,
                       self.assigns | other.assigns, self.uses | other.uses)

    def conflicts(self, other: "Effects") -> bool:
        """Would swapping the two evaluations be observable?"""
        return ((self.writes and (other.reads or other.writes))
                or (other.writes and self.reads)
                or bool(self.assigns & (other.uses | other.assigns))
                or bool(other.assigns & self.uses))


NONE_ = Effects()
READS = Effects(reads=True)
WRITES = Effects(reads=True, writes=True)


class EffectAnalysis:
    def __init__(self) -> None:
        self._memo: dict[int, Effects] = {}
        self._quiet_memo: dict[FuncInfo, bool] = {}
        self.mutable: set[VarInfo] = set()      # fields assigned outside __init__
        self.dynamic: set[str] = set()          # attributes reached by name

    def of(self, node: ast.AST) -> Effects:
        found = self._memo.get(id(node))
        if found is None:
            found = self._memo[id(node)] = self._compute(node)
        return found

    def _children(self, node: ast.AST) -> Effects:
        out = NONE_
        for child in ast.iter_child_nodes(node):
            out |= self.of(child)
        return out

    def _func(self, func: object) -> Effects:
        if getattr(func, "pure", False) or isinstance(func, FuncInfo) and self._quiet(func):
            return READS
        return WRITES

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
        if isinstance(node, (ast.Return, ast.Expr)):
            return node.value is None or not self.of(node.value).writes
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            return not grows_in_place(node) and (
                node.value is None or not self.of(node.value).writes) and all(
                self._own_target(t, func) for t in targets)
        if isinstance(node, ast.If):
            return not self.of(node.test).writes and all(
                self._quiet_statement(s, func) for s in [*node.body, *node.orelse])
        return False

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
        for one in [getattr(node, "op_call", None), *(getattr(node, "op_calls", None) or [])]:
            func = getattr(one, "func", None)
            if func is not None:
                out |= self._func(func)
        if isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Compare)):
            operands = [c for c in ast.iter_child_nodes(node) if isinstance(c, ast.expr)]
            if any(getattr(c, "ty", None) not in _VALUES for c in operands):
                out |= READS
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
            calls_back = any(self._runs_user_code(a) for a in node.args) or any(
                self._runs_user_code(k.value) for k in node.keywords)
            if name in _HARMLESS and not calls_back:
                return out | READS
        return WRITES | out

    def _runs_user_code(self, arg: ast.AST) -> bool:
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


__all__ = ["EffectAnalysis", "Effects", "READS", "WRITES", "NONE_"]
