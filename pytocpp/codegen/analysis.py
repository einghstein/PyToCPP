"""Where variables are used, whether they are assigned, and where to declare them.

Python scopes variables to the whole function; C++ to a block.  ``Placement``
finds, for every local variable, the innermost place where one declaration serves
all uses, preferably the first assignment itself.  ``Flow`` is a definite
assignment analysis; variables that may be read before they are assigned get a
flag so that the UnboundLocalError Python raises is raised in C++ as well.
"""
from __future__ import annotations

import ast
from typing import Callable, Iterable, Optional

from ..model import CallInfo, ClassInfo, FuncInfo, StubFunc, VarInfo
from ..types import NONE

State = Optional[frozenset]          # definitely assigned variables; None = unreachable
FUNCTIONS = (ast.FunctionDef, ast.Lambda)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def yields(node: ast.AST) -> bool:
    """Is there a `yield` in this expression, outside of functions of its own?"""
    todo = [node]
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
        if not isinstance(node, FUNCTIONS):
            todo.extend(ast.iter_child_nodes(node))
    return False


def builds_table(body: list[ast.stmt]) -> bool:
    """Code without loops that has a long list, tuple, set or dict in it."""
    nodes = [n for s in body if not isinstance(s, (ast.FunctionDef, ast.ClassDef)) for n in ast.walk(s)]
    return not any(isinstance(n, (ast.For, ast.While, *COMPREHENSIONS)) for n in nodes) and any(
        len(getattr(n, "elts", None) or getattr(n, "keys", None) or ()) > 32 for n in nodes
        if isinstance(n, (ast.List, ast.Tuple, ast.Set, ast.Dict)))


def is_true(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value)


def is_false(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and not node.value


def var_of(node: ast.AST) -> Optional[VarInfo]:
    sym = getattr(node, "sym", None)
    return sym if isinstance(sym, VarInfo) else None


def bound_names(node: ast.AST) -> list[VarInfo]:
    """Variables bound by nodes that are not plain Name targets."""
    out: list[VarInfo] = []
    if isinstance(node, ast.ExceptHandler):
        info = getattr(node, "info", None)
        if isinstance(info, VarInfo):
            out.append(info)
    elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        func = getattr(node, "func", None)
        if isinstance(func, FuncInfo) and func.decorated_as is not None:
            out.append(func.decorated_as)
    elif isinstance(node, (ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
        info = getattr(node, "info", None) or getattr(node, "sym", None)
        if isinstance(info, VarInfo):
            out.append(info)
    return out


def never_returns(node: ast.expr) -> bool:
    """A call such as sys.exit() that always raises."""
    call = getattr(node, "call", None)
    if not isinstance(call, CallInfo):
        return False
    stub = call.target if isinstance(call.target, StubFunc) else call.stub
    ret = getattr(stub, "ret", None)
    return isinstance(ret, ast.Name) and ret.id in ("NoReturn", "Never")


def may_suppress(item: ast.withitem) -> bool:
    """Can this context manager swallow an exception raised in the body?"""
    ty = getattr(item.context_expr, "ty", None)
    cls = getattr(ty, "cls", None)
    if isinstance(cls, ClassInfo):
        leave = cls.find_method("__exit__")
        return leave is None or leave.ret.type is not NONE
    call = getattr(item.context_expr, "call", None)
    if call is not None and isinstance(call.target, FuncInfo):
        return True                     # a @contextmanager may catch and return
    return cls is None or cls.name == "suppress"


class Refs:
    """Which variables a subtree mentions (nested functions included)."""

    def __init__(self) -> None:
        self._memo: dict[int, tuple[ast.AST, frozenset]] = {}  # with the node: a freed one gives its id away
        self.in_defs: set[VarInfo] = set()      # used inside a nested `def`

    def of(self, node: ast.AST) -> frozenset:
        found = self._memo.get(id(node))
        if found is None:
            out: set[VarInfo] = set(bound_names(node))
            info = var_of(node) if isinstance(node, ast.Name) else None
            if info is not None:
                out.add(info)
            for child in ast.iter_child_nodes(node):
                out |= self.of(child)
            if isinstance(node, ast.FunctionDef):
                for stmt in node.body:
                    self.in_defs |= self.of(stmt)
            found = self._memo[id(node)] = (node, frozenset(out))
        return found[1]

    def of_all(self, nodes: Iterable[Optional[ast.AST]]) -> frozenset:
        out: frozenset = frozenset()
        for node in nodes:
            if node is not None:
                out |= self.of(node)
        return out


class Flow:
    """Definite assignment.  ``unbound`` collects variables that may be read early."""

    def __init__(self, tracked: Iterable[VarInfo], strict: bool = False) -> None:
        self.tracked = set(tracked)
        self.strict = strict            # nested functions read their captures at once
        self.unbound: set[VarInfo] = set()
        self._breaks: list[list[State]] = []

    @staticmethod
    def meet(*states: State) -> State:
        live = [s for s in states if s is not None]
        return frozenset.intersection(*live) if live else None

    def _read(self, info: Optional[VarInfo], state: State) -> None:
        if info in self.tracked and state is not None and info not in state:
            self.unbound.add(info)

    @staticmethod
    def _bind(state: State, infos: Iterable[VarInfo]) -> State:
        return None if state is None else state | frozenset(infos)

    # -- expressions -------------------------------------------------------
    def expr(self, node: Optional[ast.AST], state: State) -> State:
        if node is None:
            return state
        if isinstance(node, ast.Name):
            info = var_of(node)
            if isinstance(node.ctx, ast.Store):
                return self._bind(state, [info] if info else [])
            self._read(info, state)
            return state
        if isinstance(node, (ast.BoolOp, ast.IfExp)):
            return self.meet(*self.cond(node, state))
        if isinstance(node, ast.NamedExpr):
            return self.expr(node.target, self.expr(node.value, state))
        if isinstance(node, FUNCTIONS):
            return self._function(node, state)
        if isinstance(node, COMPREHENSIONS):
            inner = self.expr(node.generators[0].iter, state)
            for gen in node.generators:
                inner = self.expr(gen.target, self.expr(gen.iter, inner))
                for test in gen.ifs:
                    inner = self.cond(test, inner)[0]
            for part in ("elt", "key", "value"):
                self.expr(getattr(node, part, None), inner)
            return state
        for child in ast.iter_child_nodes(node):
            state = self.expr(child, state)
        return state

    def _function(self, node: ast.AST, state: State) -> State:
        for default in [*node.args.defaults, *node.args.kw_defaults]:
            self.expr(default, state)
        if self.strict and state is not None:
            body = node.body if isinstance(node.body, list) else [node.body]
            for info in Refs().of_all(body):
                self._read(info, state)
        return state

    def cond(self, node: ast.expr, state: State) -> tuple[State, State]:
        """States when the condition is true and when it is false."""
        const = getattr(node, "const", None)
        if is_true(node) or const is True:
            return state, None
        if is_false(node) or const is False:
            return None, state
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            yes, no = self.cond(node.operand, state)
            return no, yes
        if isinstance(node, ast.BoolOp):
            stops_on_false = isinstance(node.op, ast.And)
            stopped: list[State] = []
            for value in node.values:
                yes, no = self.cond(value, state)
                state, stop = (yes, no) if stops_on_false else (no, yes)
                stopped.append(stop)
            out = self.meet(*stopped)
            return (state, out) if stops_on_false else (out, state)
        if isinstance(node, ast.IfExp):
            yes, no = self.cond(node.test, state)
            after = self.meet(self.expr(node.body, yes), self.expr(node.orelse, no))
            return after, after
        state = self.expr(node, state)
        return state, state

    # -- statements --------------------------------------------------------
    def run(self, body: list[ast.stmt], state: State = frozenset()) -> State:
        for stmt in body:
            state = self.stmt(stmt, state)
        return state

    def stmt(self, node: ast.stmt, state: State) -> State:
        handler: Optional[Callable] = getattr(self, "_" + type(node).__name__, None)
        if handler is not None:
            return handler(node, state)
        for child in ast.iter_child_nodes(node):
            state = self.expr(child, state)
        return state

    def _Expr(self, node: ast.Expr, state: State) -> State:
        state = self.expr(node.value, state)
        return None if never_returns(node.value) else state

    def _Assign(self, node: ast.Assign, state: State) -> State:
        state = self.expr(node.value, state)
        for target in node.targets:
            state = self.expr(target, state)
        return state

    def _AnnAssign(self, node: ast.AnnAssign, state: State) -> State:
        if node.value is None:
            return state
        return self.expr(node.target, self.expr(node.value, state))

    def _AugAssign(self, node: ast.AugAssign, state: State) -> State:
        self._read(var_of(node.target), state)
        return self.expr(node.target, self.expr(node.value, state))

    def _Delete(self, node: ast.Delete, state: State) -> State:
        for target in node.targets:
            info = var_of(target)
            if info is None:
                state = self.expr(target, state)
                continue
            self._read(info, state)
            if state is not None:
                state = state - {info}
        return state

    def _Return(self, node: ast.Return, state: State) -> State:
        self.expr(node.value, state)
        return None

    def _Raise(self, node: ast.Raise, state: State) -> State:
        self.expr(node.cause, self.expr(node.exc, state))
        return None

    def _Assert(self, node: ast.Assert, state: State) -> State:
        yes, no = self.cond(node.test, state)
        self.expr(node.msg, no)
        return yes

    def _Break(self, node: ast.Break, state: State) -> State:
        self._breaks[-1].append(state)
        return None

    def _Continue(self, node: ast.Continue, state: State) -> State:
        return None

    def _If(self, node: ast.If, state: State) -> State:
        const = getattr(node, "const", None)
        yes, no = self.cond(node.test, state)
        if const is True:
            no = None
        elif const is False:
            yes = None
        return self.meet(self.run(node.body, yes), self.run(node.orelse, no))

    def _loop(self, node, entry: State, leave: State) -> State:
        self._breaks.append([])
        end = self.run(node.body, entry)
        if entry is not None and end is not None and leave is not None:
            leave = leave - (entry - end)           # `del` inside the body
        breaks = self._breaks.pop()
        return self.meet(self.run(node.orelse, leave), *breaks)

    def _While(self, node: ast.While, state: State) -> State:
        return self._loop(node, *self.cond(node.test, state))

    def _For(self, node: ast.For, state: State) -> State:
        state = self.expr(node.iter, state)
        return self._loop(node, self.expr(node.target, state), state)

    def _With(self, node: ast.With, state: State) -> State:
        suppressing = False
        for item in node.items:
            state = self.expr(item.context_expr, state)
            state = self.expr(item.optional_vars, state)
            suppressing = suppressing or may_suppress(item)
        end = self.run(node.body, state)
        return self.meet(end, state) if suppressing else end

    def _Try(self, node: ast.Try, state: State) -> State:
        end = self.run(node.body, state)
        failed = state if end is None or state is None else state & (end | state)
        end = self.run(node.orelse, end)
        ends = [end]
        for handler in node.handlers:
            self.expr(handler.type, failed)
            names = frozenset(bound_names(handler))
            after = self.run(handler.body, self._bind(failed, names))
            ends.append(None if after is None else after - names)
        normal = self.meet(*ends)
        if not node.finalbody:
            return normal
        self.run(node.finalbody, failed)
        return self.run(node.finalbody, normal)

    def _Match(self, node: ast.Match, state: State) -> State:
        state = self.expr(node.subject, state)
        ends: list[State] = []
        rest = state
        for case in node.cases:
            names = [i for n in ast.walk(case.pattern) for i in bound_names(n)]
            entry = self._bind(rest, names)
            if case.guard is not None:
                entry, _ = self.cond(case.guard, entry)
            ends.append(self.run(case.body, entry))
            if case.guard is None and irrefutable(case.pattern):
                rest = None
        return self.meet(rest, *ends)

    def _FunctionDef(self, node: ast.FunctionDef, state: State) -> State:
        for decorator in node.decorator_list:
            state = self.expr(decorator, state)
        return self._bind(self._function(node, state), bound_names(node))

    def _ClassDef(self, node: ast.ClassDef, state: State) -> State:
        return state

    def _Import(self, node: ast.stmt, state: State) -> State:
        return state

    _ImportFrom = _Global = _Nonlocal = _Pass = _Import


def irrefutable(pattern: ast.pattern) -> bool:
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or irrefutable(pattern.pattern)
    if isinstance(pattern, ast.MatchOr):
        return any(irrefutable(p) for p in pattern.patterns)
    return False


def target_names(target: ast.expr) -> list[VarInfo]:
    """Variables bound directly by an assignment target, in order."""
    if isinstance(target, ast.Name):
        info = var_of(target)
        return [info] if info else []
    if isinstance(target, (ast.Tuple, ast.List)):
        return [i for e in target.elts for i in target_names(e)]
    if isinstance(target, ast.Starred):
        return target_names(target.value)
    return []


class Placement:
    """Declaration places for the local variables of one function body."""

    def __init__(self, body: list[ast.stmt], tracked: Iterable[VarInfo],
                 cells: Callable[[VarInfo], bool]) -> None:
        self.refs = Refs()
        self.before: dict[int, list[VarInfo]] = {}   # id(stmt) -> own declaration line
        self.at: dict[int, set[VarInfo]] = {}        # id(node) -> declared by the node
        tracked = list(dict.fromkeys(tracked))
        flow = Flow(tracked)
        self.falls_through = flow.run(body) is not None
        self.maybe_unbound = flow.unbound
        used = self.refs.of_all(body)
        for info in tracked:
            if info not in used:
                continue
            if cells(info) or info in self.maybe_unbound:
                self._outermost(info, body)
            else:
                self._place(info, body, None)

    def _outermost(self, info: VarInfo, body: list[ast.stmt]) -> None:
        first = next(s for s in body if info in self.refs.of(s))
        if self._assigns(info, first) and info not in self.maybe_unbound:
            self.at.setdefault(id(first), set()).add(info)
        else:
            self.before.setdefault(id(first), []).append(info)

    def _assigns(self, info: VarInfo, stmt: ast.stmt) -> bool:
        """Is this a plain assignment that can double as the declaration?"""
        if isinstance(stmt, ast.Assign):
            targets, value = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets, value = [stmt.target], stmt.value
        elif isinstance(stmt, ast.FunctionDef):
            return info in bound_names(stmt) and not any(
                info in self.refs.of(s) for s in stmt.body)
        else:
            return False
        names = [n for t in targets for n in target_names(t)]
        if names.count(info) != 1 or info in self.refs.of(value):
            return False
        return not any(info in self.refs.of(sub) for t in targets for sub in ast.walk(t)
                       if isinstance(sub, (ast.Subscript, ast.Attribute)))

    def _self_contained(self, info: VarInfo, stmt: ast.stmt) -> bool:
        flow = Flow([info], strict=True)
        flow._breaks.append([])
        flow.stmt(stmt, frozenset())
        return info not in flow.unbound

    def _place(self, info: VarInfo, block: list[ast.stmt],
               elif_head: Optional[ast.stmt]) -> None:
        users = [s for s in block if info in self.refs.of(s)]
        compound = [s for s in users if hasattr(s, "body") or isinstance(s, ast.Match)]
        separate = (len(users) == 1 or info not in self.refs.in_defs)
        if len(compound) == len(users) and separate and all(
                self._self_contained(info, s) for s in users):
            for stmt in users:
                self._push(info, stmt, elif_head or stmt)
            heads = [s for s in users if info in self.before.get(id(elif_head or s), [])]
            for stmt in heads[1:]:                            # `if m := a(): ...` twice in one block
                self.before[id(stmt)].remove(info)
            return
        first = users[0]
        if self._assigns(info, first):
            self.at.setdefault(id(first), set()).add(info)
        else:
            self._before(info, elif_head or first)

    def _before(self, info: VarInfo, stmt: ast.stmt) -> None:
        self.before.setdefault(id(stmt), []).append(info)

    def _in(self, info: VarInfo, block: list[ast.stmt]) -> bool:
        return any(info in self.refs.of(s) for s in block)

    def _push(self, info: VarInfo, stmt: ast.stmt, head: ast.stmt) -> None:
        """Declare inside one compound statement that uses ``info`` on its own."""
        if isinstance(stmt, (ast.For, ast.With)):
            if isinstance(stmt, ast.For):
                header, targets = [stmt.iter], [stmt.target]
                blocks = [stmt.body, stmt.orelse]
            else:
                header = [i.context_expr for i in stmt.items]
                targets = [i.optional_vars for i in stmt.items if i.optional_vars]
                blocks = [stmt.body]
            names = [n for t in targets for n in target_names(t)]
            if info in self.refs.of_all(header):
                return self._before(info, head)
            if info in self.refs.of_all(targets):
                if names.count(info) == 1 and not any(self._in(info, b) for b in blocks[1:]):
                    self.at.setdefault(id(stmt), set()).add(info)
                    return None
                return self._before(info, head)
            return self._branches(info, blocks, head, independent=False)
        if isinstance(stmt, (ast.If, ast.While)):
            if info in self.refs.of(stmt.test):
                return self._before(info, head)
            if isinstance(stmt, ast.While):
                return self._branches(info, [stmt.body, stmt.orelse], head, independent=False)
            if self._in(info, stmt.body):
                self._place(info, stmt.body, None)
            if self._in(info, stmt.orelse):
                nested = len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If)
                self._place(info, stmt.orelse, head if nested else None)
            return None
        if isinstance(stmt, ast.Try):
            plain = [stmt.body, stmt.orelse, stmt.finalbody]
            handlers = [h for h in stmt.handlers if info in self.refs.of(h)]
            if handlers and not any(self._in(info, b) for b in plain):
                for handler in handlers:
                    if info in bound_names(handler):
                        self.at.setdefault(id(handler), set()).add(info)
                    elif self._in(info, handler.body):
                        self._place(info, handler.body, None)
                return None
            if handlers:
                return self._before(info, head)
            return self._branches(info, plain, head, independent=False)
        if isinstance(stmt, ast.Match):
            if info in self.refs.of(stmt.subject):
                return self._before(info, head)
            for case in stmt.cases:
                if info in self.refs.of(case.pattern):
                    self.at.setdefault(id(case), set()).add(info)
                elif case.guard is not None and info in self.refs.of(case.guard):
                    self._before(info, head)
                    return None
                elif self._in(info, case.body):
                    self._place(info, case.body, None)
            return None
        return self._before(info, head)

    def _branches(self, info: VarInfo, blocks: list[list[ast.stmt]], head: ast.stmt,
                  independent: bool) -> None:
        using = [b for b in blocks if self._in(info, b)]
        if len(using) == 1 or (independent and using):
            for block in using:
                self._place(info, block, None)
        else:
            self._before(info, head)
