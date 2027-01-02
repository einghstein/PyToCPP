"""Which integers fit in a C++ ``int``, proven from the program.

Python's ints never overflow and C++'s do, without a word, so a variable becomes an
``int`` only if every value it can ever have is known to be small.  This is an interval
analysis of one scope at a time: it follows assignments, conditions and loops, and it
knows how often a ``for`` over a range can run, which bounds counters and sums.

A parameter has the values of all its arguments and a call those of all ``return``s, for
functions that are only called, never used as values.  The first round takes both as
unlimited; each further round uses what the one before found.  Every round is right by
itself, so it can stop at any time.

``Ranges.native`` has the variables, ``results`` the functions; the operators whose operands and result are plain
ints have ``node.native``.  Everything else stays a checked py::Int.
"""
from __future__ import annotations

import ast
from typing import Iterable, Iterator, Optional

from ..model import ClassInfo, FuncInfo, ModuleInfo, Program, VarInfo
from ..types import INT, type_of

INF = float("inf")
LIMIT = 2**31 - 1                       # also for negative numbers: -x has to fit as well
Span = tuple                            # (lowest, highest), either may be infinite
TOP: Span = (-INF, INF)
Env = Optional[dict]                    # variable -> Span; None: this is never reached
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_HUGE = 2**80                           # as good as infinite
_BUDGET = 30_000                        # steps for one scope, then it is left as it was
_ROUNDS = 5
_ALL_STEPS = 200_000                    # for the whole program: no further round after that


class _TooMuch(Exception):
    pass


def join(a: Optional[Span], b: Optional[Span]) -> Optional[Span]:
    if a is None or b is None:
        return b if a is None else a
    return min(a[0], b[0]), max(a[1], b[1])


def fits(span: Optional[Span]) -> bool:
    return span is not None and -LIMIT <= span[0] and span[1] <= LIMIT


def _times(x, y):
    return 0 if x == 0 or y == 0 else x * y


def _product(a: Span, b: Span) -> Span:
    ends = [_times(x, y) for x in a for y in b]
    return min(ends), max(ends)


def _same_scope(nodes: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """The nodes that run as part of these, not the bodies of functions and classes in them."""
    todo = list(nodes)
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (*_SCOPES, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(node))


def _looked_at(nodes: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """The nodes the analysis of a scope gets to, unless they are never reached."""
    todo = list(nodes)
    while todo:
        node = todo.pop()
        yield node
        if isinstance(node, _SCOPES):
            continue
        if isinstance(node, (ast.ClassDef, ast.ExceptHandler)):
            todo.extend(node.body)
        elif isinstance(node, ast.withitem):
            todo.append(node.context_expr)
        elif isinstance(node, ast.match_case):
            todo.extend([*node.body, *([node.guard] if node.guard else [])])
        elif isinstance(node, ast.AnnAssign):
            todo.extend([node.target, node.value] if node.value is not None else [])
        elif isinstance(node, ast.comprehension):
            todo.extend([node.iter, *node.ifs])
        else:
            todo.extend(ast.iter_child_nodes(node))


def _var(node: ast.AST) -> Optional[VarInfo]:
    sym = getattr(node, "sym", None)
    return sym if isinstance(node, ast.Name) and isinstance(sym, VarInfo) else None


def _joined(a: Env, b: Env) -> Env:
    if a is None or b is None:
        return b if a is None else a
    return {v: join(a.get(v), b.get(v)) for v in {**a, **b}}


class Ranges:

    def __init__(self, program: Program) -> None:
        self.native: set[VarInfo] = set()
        self.results: set[FuncInfo] = set()              # functions that return an int
        self.home: dict[VarInfo, object] = {}            # the only scope that assigns it
        self.stores: dict[VarInfo, int] = {}
        self.given: dict[VarInfo, Span] = {}             # parameters, from the round before
        self.gives: dict[FuncInfo, Span] = {}            # results, from the round before
        self._start_round()
        scopes: list[tuple[object, list[ast.stmt]]] = [(m, m.tree.body) for m in program.modules]
        scopes += [(f, f.node.body) for f in program.functions
                   if isinstance(getattr(f, "node", None), ast.FunctionDef)]
        for scope, body in scopes:
            self._find(scope, body)
        scopes.sort(key=lambda s: self._depth(s[0]))     # an outer scope comes before those in it
        self.known = self._only_called(program, scopes)
        for func in self.known:
            for param in func.params:                    # never assigned: it has no stores
                if self.home.setdefault(param.info, func) is not func:
                    self.home[param.info] = None
        mine = {p.info for f in self.known for p in f.params}
        self.tracked = {v for v, scope in self.home.items() if scope is not None and self._may(v, v in mine)}
        total = 0
        for _ in range(_ROUNDS):
            self._start_round()
            operators: list[ast.AST] = []
            for scope, body in scopes:
                operators += self._analyse(scope, body)
                self.done.add(id(scope))
                total += self.steps
            given = {v: self.passed.get(v, TOP) for v in mine}
            gives = {f: self.returned.get(f, TOP) for f in self.known}
            if (given, gives) == (self.given, self.gives) or total > _ALL_STEPS:
                break
            self.given, self.gives = given, gives
        self._settle(operators)

    def _start_round(self) -> None:
        self.values: dict[object, list[ast.AST]] = {}    # what a variable is assigned, a function returns
        self.held: dict[VarInfo, Span] = {}              # everything it ever holds
        self.spans: dict[int, Span] = {}                 # results of operators, by id(node)
        self.growth: dict[int, Span] = {}                # what `x += ...` adds
        self.divides: dict[int, bool] = {}
        self.shifts: dict[int, bool] = {}
        self.done: set[int] = set()                      # scopes whose variables are all known
        self.passed: dict[VarInfo, Span] = {}            # the arguments seen for a parameter
        self.returned: dict[FuncInfo, Span] = {}

    # -- functions ---------------------------------------------------------
    @staticmethod
    def _only_called(program: Program, scopes: list) -> set[FuncInfo]:
        """The functions of which every call is known, and is looked at."""
        known = set()
        for func in program.functions:
            if func.kind in ("function", "nested") and not (
                    func.used_as_value or func.escapes or func.decorators or func.decorated_as is not None or func.cache
                    or func.is_generator or func.is_coroutine or func.is_contextmanager or func.cls is not None):
                if all(p.kind in ("pos", "kwonly") and not p.static_default and Ranges._simple_default(p.default)
                       for p in func.params):
                    known.add(func)
        for func in program.functions:                   # may be declared as a py::Func first
            known -= {other for other in func.captured_funcs if other.kind == "nested" and other.parent is func.parent}
        seen = {id(n) for _, body in scopes for n in _looked_at(body)}
        trees = [m.tree for m in program.modules] + [f.node for f in program.functions]
        for tree in trees:
            for node in ast.walk(tree):
                for call in (getattr(node, "call", None), getattr(node, "op_call", None), *(getattr(node, "op_calls", None) or ())):
                    target = getattr(call, "target", None)
                    if isinstance(target, FuncInfo) and target in known and not (
                            call.kind == "func" and isinstance(node, ast.Call) and id(node) in seen
                            and not any(a.param is None or a.items is not None or a.kw_items is not None for a in call.args)):
                        known.discard(target)
        return known

    @staticmethod
    def _simple_default(node: Optional[ast.expr]) -> bool:
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            node = node.operand
        return node is None or isinstance(node, ast.Constant)

    def _call(self, node: ast.Call, env: dict) -> Span:
        """A call of a function of the program: what it is given, and what it gives."""
        spans = {}
        for child in [node.func, *node.args, *(k.value for k in node.keywords)]:
            spans[id(child)] = self._eval(child, env)
        call = getattr(node, "call", None)
        func = getattr(call, "target", None)
        if not isinstance(func, FuncInfo) or func not in self.known:
            return TOP
        if self.final:
            received = set()
            for arg in call.args:
                value = arg.param.default if arg.is_default else arg.expr
                span = self._eval(value, env) if arg.is_default and value is not None else spans.get(id(value), TOP)
                received.add(arg.param.info)
                self._pass(arg.param.info, span, value)
            for param in func.params:
                if param.info not in received:
                    self._pass(param.info, TOP, None)
        return self.gives.get(func, TOP)

    def _pass(self, info: VarInfo, span: Span, value: Optional[ast.AST]) -> None:
        self.passed[info] = join(self.passed.get(info), span)
        self._value(info, value)

    def _value(self, key: object, value: Optional[ast.AST]) -> None:
        values = self.values.setdefault(key, [])
        if value is not None and not any(v is value for v in values):
            values.append(value)

    @staticmethod
    def _depth(scope: object) -> int:
        depth = 0
        while isinstance(scope, FuncInfo):
            scope, depth = scope.parent, depth + 1
        return depth

    # -- candidates --------------------------------------------------------
    def _may(self, info: VarInfo, is_param: bool) -> bool:
        return ((is_param or info.kind in ("local", "global")) and type_of(info.var) is INT and not info.remote
                and not info.needs_cell and not info.is_handler
                and info.assign_count == self.stores.get(info, 0) + is_param)

    def _find(self, scope: object, body: list[ast.stmt]) -> None:
        """Count the assignments in one scope; a variable with an unusual one is no candidate."""
        plain: set[int] = set()
        for node in _same_scope(body):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if node.value is not None:
                        plain.update(id(t) for t, _ in self._pairs(target, node.value))
            elif isinstance(node, ast.AugAssign):
                plain.add(id(node.target))
            elif isinstance(node, (ast.For, ast.comprehension)) and self._range(node.iter):
                if not getattr(node, "is_async", 0):
                    plain.add(id(node.target))
        for node in _same_scope(body):                   # `finally` also runs after a break
            for part in getattr(node, "finalbody", ()):
                plain -= {id(n) for n in ast.walk(part)}
        for node in _same_scope(body):
            info = _var(node)
            if info is not None and not isinstance(node.ctx, ast.Load):
                self.stores[info] = self.stores.get(info, 0) + 1
                known = self.home.setdefault(info, scope)
                if known is not scope or id(node) not in plain or not isinstance(node.ctx, ast.Store):
                    self.home[info] = None
            elif isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
                sym = getattr(node, "sym", None)         # module.x = 1
                if isinstance(sym, VarInfo):
                    self.home[sym] = None
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    sym = getattr(alias, "sym", None)
                    if isinstance(sym, VarInfo) and sym.owner is scope:
                        self.home[sym] = None

    @staticmethod
    def _pairs(target: ast.expr, value: ast.expr) -> list[tuple[ast.expr, ast.expr]]:
        """Each target with its value, as far as `a, b = x, y` shows it."""
        if not isinstance(target, (ast.Tuple, ast.List)):
            return [(target, value)]
        if isinstance(value, ast.Tuple) and len(value.elts) == len(target.elts) and not any(
                isinstance(e, (ast.Starred, ast.Tuple, ast.List)) for e in [*target.elts, *value.elts]):
            return list(zip(target.elts, value.elts))
        return []

    @staticmethod
    def _range(node: ast.expr) -> Optional[list[ast.expr]]:
        """The arguments of a range(...) call."""
        cls = getattr(getattr(node, "func", None), "sym", None)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range" \
                and not isinstance(cls, (VarInfo, FuncInfo, ClassInfo)) and not node.keywords \
                and 1 <= len(node.args) <= 3 and not any(isinstance(a, ast.Starred) for a in node.args):
            return node.args
        return None

    # -- one scope ---------------------------------------------------------
    def _analyse(self, scope: object, body: list[ast.stmt]) -> list[ast.AST]:
        self.scope = scope if isinstance(scope, FuncInfo) and scope in self.known else None
        params = [p.info for p in self.scope.params if p.info in self.tracked] if self.scope else []
        self.steps = 0
        self.final = True                                # do the spans count?
        self.loops: list[dict] = []
        self.logs: list[dict] = []
        self.trips: dict[int, float] = {}
        mine = [n for n in _same_scope(body) if isinstance(n, (ast.BinOp, ast.AugAssign, ast.UnaryOp, ast.IfExp, ast.Name))]
        start: dict = {}
        for info in params:
            self._set(start, info, self.given.get(info, TOP), None)
        try:
            self._block(body, start)
        except _TooMuch:
            self.held.update({info: TOP for info in params})
            if self.scope:
                self.returned[self.scope] = TOP
            for node in _same_scope(body):
                func = getattr(getattr(node, "call", None), "target", None)
                if isinstance(func, FuncInfo) and func in self.known:
                    self.passed.update({p.info: TOP for p in func.params})
            for node in mine:
                self.spans.pop(id(node), None)
                info = _var(node)
                if info is not None and not isinstance(node.ctx, ast.Load):
                    self.held[info] = TOP
        return mine

    def _block(self, body: list[ast.stmt], env: Env) -> Env:
        for stmt in body:
            if env is None:
                break
            env = self._stmt(stmt, env)
        return env

    def _set(self, env: dict, info: Optional[VarInfo], span: Span, value: Optional[ast.AST]) -> None:
        if info not in self.tracked:
            return
        env[info] = span
        for log in self.logs:
            log[info] = join(log.get(info), span)
        if self.final:
            self.held[info] = join(self.held.get(info), span)
            self._value(info, value)

    def _stmt(self, s: ast.stmt, env: dict) -> Env:
        self.steps += 1
        if self.steps > _BUDGET:
            raise _TooMuch
        if isinstance(s, (ast.Assign, ast.AnnAssign)):
            return self._assign(s, env)
        if isinstance(s, ast.AugAssign):
            span = self._operator(s, s.op, self._eval(s.target, env), self._eval(s.value, env))
            self._set(env, _var(s.target), span, s)
            return env
        if isinstance(s, ast.If):
            self._eval(s.test, env)
            yes = self._block(s.body, self._when(s.test, True, env))
            return _joined(yes, self._block(s.orelse, self._when(s.test, False, env)))
        if isinstance(s, ast.While):
            return self._while(s, env)
        if isinstance(s, ast.For):
            return self._for(s, env)
        if isinstance(s, ast.Return) and s.value is not None:
            span = self._eval(s.value, env)
            if self.scope and self.final:
                self.returned[self.scope] = join(self.returned.get(self.scope), span)
                self._value(self.scope, s.value)
            return None
        if isinstance(s, (ast.Return, ast.Raise)):
            self._children(s, env)
            return None
        if isinstance(s, (ast.Break, ast.Continue)):
            loop, key = self.loops[-1], type(s).__name__
            loop[key] = _joined(loop.get(key), dict(env))
            return None
        if isinstance(s, (ast.Try, ast.With, ast.Match)) or type(s).__name__ == "TryStar":
            return self._guarded(s, env)
        if isinstance(s, ast.ClassDef):
            return self._block(s.body, env)
        if not isinstance(s, _SCOPES):                   # defaults are not written where they stand
            self._children(s, env)
        return env

    def _children(self, node: ast.AST, env: dict) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.expr):
                self._eval(child, env)

    def _assign(self, s, env: dict) -> dict:
        if s.value is None:
            return env
        self._eval(s.value, env)
        found = []
        for target in s.targets if isinstance(s, ast.Assign) else [s.target]:
            if _var(target) is None:
                self._eval(target, env)
            found += [(_var(t), self._eval(v, env), v) for t, v in self._pairs(target, s.value)]
        for info, span, value in found:
            self._set(env, info, span, value)
        return env

    def _guarded(self, s, env: dict) -> Env:
        """try, with and match: a handler can start after any assignment in the body."""
        log: dict = {}
        start = dict(env)
        self.logs.append(log)
        ends: list[Env] = []
        if isinstance(s, ast.With):
            for item in s.items:
                self._eval(item.context_expr, env)
            ends = [self._block(s.body, env), {**start}]
        elif isinstance(s, ast.Match):
            self._eval(s.subject, env)
            for case in s.cases:
                here = dict(env)
                if case.guard is not None:
                    self._eval(case.guard, here)
                ends.append(self._block(case.body, here))
            ends.append({**start})
        else:
            end = self._block(s.body, env)
            ends.append(self._block(s.orelse, end) if end is not None else None)
            for handler in s.handlers:
                ends.append(self._block(handler.body, _joined(dict(start), dict(log))))
        self.logs.pop()
        out: Env = None
        for end in ends:
            out = _joined(out, end)
        if not isinstance(s, ast.Match):
            if isinstance(s, ast.With) or s.finalbody:
                out = _joined(out, _joined(start, log))
            if not isinstance(s, ast.With) and s.finalbody:
                out = self._block(s.finalbody, out)
        return out

    # -- loops -------------------------------------------------------------
    def _round(self, s, head: dict, enter) -> tuple[Env, Env]:
        """Once through the body: the state at its end, and that after a `break`."""
        self.loops.append({})
        end = self._block(s.body, enter(dict(head)))
        loop = self.loops.pop()
        return _joined(end, loop.get("Continue")), loop.get("Break")

    def _stable(self, s, env: dict, enter) -> dict:
        """A state that holds whenever the body starts, or the loop ends by itself."""
        final, self.final = self.final, False
        head = dict(env)
        for attempt in range(6):
            end, _ = self._round(s, head, enter)
            new = _joined(head, end) or {}
            if new == head:
                break
            for info, span in new.items():               # jump to the end of where this is going
                old = head.get(info)
                if old is not None and old != span:
                    low = 0 if span[0] >= 0 else -INF    # many things never get below 0
                    new[info] = (low if span[0] < old[0] else old[0], INF if span[1] > old[1] else old[1])
            head = new
        else:
            stored = {_var(n) for n in _same_scope(s.body) if _var(n) is not None and isinstance(n.ctx, ast.Store)}
            head.update({info: TOP for info in stored if info in self.tracked})
        for _ in range(2):                               # and back to what the conditions allow
            end, _ = self._round(s, head, enter)
            new = _joined(dict(env), end)
            if new == head:
                break
            head = new
        self.final = final
        return head

    def _while(self, s: ast.While, env: dict) -> Env:
        def enter(state: dict) -> Env:
            self._eval(s.test, state)
            return self._when(s.test, True, state)

        self.trips[id(s)] = INF
        head = self._stable(s, env, enter)
        _, broken = self._round(s, head, enter)
        forever = isinstance(s.test, ast.Constant) and bool(s.test.value)
        after = None if forever else self._when(s.test, False, dict(head))
        return _joined(self._block(s.orelse, after), broken)

    def _for(self, s: ast.For, env: dict) -> Env:
        args = self._range(s.iter)
        self._eval(s.iter, env)
        span, count = self._range_span(args, env) if args else (TOP, INF)
        info = _var(s.target)
        if info is None:
            self._eval(s.target, env)

        def enter(state: dict) -> Env:
            self._set(state, info, span, s.iter if args else None)
            return state

        self.trips[id(s)] = count
        head = self._stable(s, env, enter)
        start, after = dict(head), dict(head)
        if count < INF:                                  # so many times, and each adds no more than that
            for var, held in head.items():
                if var is not info and var in env and not fits(held) and self._counts(s.body, var):
                    step = self._growth(s.body, var)
                    if step is not None:
                        low, high = min(step[0], 0), max(step[1], 0)
                        start[var] = (env[var][0] + _times(low, max(count - 1, 0)), env[var][1] + _times(high, max(count - 1, 0)))
                        after[var] = (env[var][0] + _times(low, count), env[var][1] + _times(high, count))
        end, broken = self._round(s, start, enter)
        for var in after:                                # the last round leaves these as they are
            if end is not None and after[var] == head[var] and var in end:
                after[var] = join(env.get(var), end[var])
        return _joined(self._block(s.orelse, after), broken)

    @staticmethod
    def _counts(body: list[ast.stmt], var: VarInfo) -> bool:
        """Is `var += ...` or `var -= ...` all that happens to it?"""
        grown = {id(n.target) for n in _same_scope(body) if isinstance(n, ast.AugAssign)
                 and isinstance(n.op, (ast.Add, ast.Sub))}
        return all(id(n) in grown for n in _same_scope(body)
                   if _var(n) is var and not isinstance(n.ctx, ast.Load))

    def _growth(self, body: list[ast.stmt], var: VarInfo) -> Optional[Span]:
        """What one round can add: the sum over all places, inner loops as often as they run."""
        low = high = 0
        for s in body:
            if isinstance(s, ast.AugAssign) and _var(s.target) is var:
                step = self.growth.get(id(s), TOP)
                if isinstance(s.op, ast.Sub):
                    step = (-step[1], -step[0])
                low, high = low + min(step[0], 0), high + max(step[1], 0)
                continue
            inner = [c for c in ast.iter_child_nodes(s) if isinstance(c, (ast.stmt, ast.excepthandler, ast.match_case))]
            if not inner or isinstance(s, (*_SCOPES, ast.ClassDef)):
                continue
            step = self._growth(inner, var)
            if step is None:
                return None
            times = self.trips.get(id(s), INF) if isinstance(s, (ast.For, ast.While)) else 1
            low, high = low + _times(step[0], times), high + _times(step[1], times)
        return None if low == -INF or high == INF else (low, high)

    def _range_span(self, args: list[ast.expr], env: dict) -> tuple[Span, float]:
        """The values of a range and the most there can be of them."""
        spans = [self._eval(a, env) for a in args]
        start, stop = ((0, 0), spans[0]) if len(spans) == 1 else spans[:2]
        step = spans[2] if len(spans) == 3 else (1, 1)
        if step[0] != step[1] or step[0] in (0, INF, -INF):
            return TOP, INF
        by = step[0]
        if by > 0:
            span = start[0], max(start[0], stop[1] - 1)
            room = stop[1] - start[0]
        else:
            span = min(start[1], stop[0] + 1), start[1]
            room = start[1] - stop[0]
        if room != room or room == INF:                  # inf - inf
            return (TOP if span[0] != span[0] or span[1] != span[1] else span), INF
        return span, max(0, -(-room // abs(by)))

    def may_pass(self, args: list[ast.expr], by: int) -> bool:
        """Can a counter also hold the first value behind the range?"""
        stop = args[1] if len(args) > 1 else args[0]
        span = self.spans.get(id(stop)) or self._eval(stop, {})
        if isinstance(stop, ast.Name):
            span = self.held.get(_var(stop), TOP)
        return fits((span[0] - abs(by), span[1] + abs(by)))

    # -- conditions --------------------------------------------------------
    def _when(self, test: ast.expr, holds: bool, env: dict) -> Env:
        """The state if ``test`` is true, or if it is false."""
        if isinstance(test, ast.Constant):
            return dict(env) if bool(test.value) is holds else None
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            return self._when(test.operand, not holds, env)
        if isinstance(test, ast.BoolOp):
            if isinstance(test.op, ast.And) is holds:    # all of them
                state: Env = dict(env)
                for value in test.values:
                    state = self._when(value, holds, state) if state is not None else None
                return state
            out: Env = None
            for value in test.values:
                out = _joined(out, self._when(value, holds, env))
            return out
        state = dict(env)
        info = _var(test)
        if info in state:                                # `while n:`
            low, high = state[info]
            if holds:
                low, high = low + (low == 0), high - (high == 0)
            elif low <= 0 <= high:
                low = high = 0
            else:
                return None
            if low > high:
                return None
            state[info] = (low, high)
        if isinstance(test, ast.Compare) and (holds or len(test.ops) == 1):
            operands = [test.left, *test.comparators]
            for left, op, right in zip(operands, test.ops, operands[1:]):
                kind = type(op)
                if not holds:
                    kind = {ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt,
                            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}.get(kind)
                if kind is None or not (self._is_int(left) and self._is_int(right)):
                    continue
                a, b = self._eval(left, state), self._eval(right, state)
                flipped = {ast.Lt: ast.Gt, ast.Gt: ast.Lt, ast.LtE: ast.GtE, ast.GtE: ast.LtE}.get(kind, kind)
                for node, mine, other, how in ((left, a, b, kind), (right, b, a, flipped)):
                    info = _var(node)
                    if info not in state:
                        continue
                    low, high = mine
                    if how is ast.Lt:
                        high = min(high, other[1] - 1)
                    elif how is ast.LtE:
                        high = min(high, other[1])
                    elif how is ast.Gt:
                        low = max(low, other[0] + 1)
                    elif how is ast.GtE:
                        low = max(low, other[0])
                    elif how is ast.Eq:
                        low, high = max(low, other[0]), min(high, other[1])
                    elif how is ast.NotEq and other[0] == other[1]:
                        low, high = low + (low == other[0]), high - (high == other[0])
                    if low > high:
                        return None
                    state[info] = (low, high)
        return state

    @staticmethod
    def _is_int(node: ast.expr) -> bool:
        return isinstance(node, ast.Constant) and type(node.value) is int \
            or type_of(getattr(node, "ty", None) or TOP_TYPE) is INT

    # -- expressions -------------------------------------------------------
    def _eval(self, node: ast.AST, env: dict) -> Span:
        """Everything the expression can be; also looks at what is inside it."""
        if isinstance(node, ast.Constant):
            return (node.value, node.value) if type(node.value) is int and abs(node.value) < _HUGE else TOP
        if isinstance(node, ast.Name):
            info = _var(node)
            if info not in self.tracked:
                return TOP
            if info in env:
                return env[info]
            return self.held.get(info, TOP) if id(self.home[info]) in self.done else TOP
        if isinstance(node, ast.BinOp):
            return self._operator(node, node.op, self._eval(node.left, env), self._eval(node.right, env))
        if isinstance(node, ast.UnaryOp):
            low, high = self._eval(node.operand, env)
            return (-high, -low) if isinstance(node.op, ast.USub) else TOP
        if isinstance(node, ast.IfExp):
            self._eval(node.test, env)
            spans = [self._eval(part, state) for part, state in (
                (node.body, self._when(node.test, True, env)), (node.orelse, self._when(node.test, False, env)))
                if state is not None]
            return join(spans[0], spans[-1]) if spans else TOP
        if isinstance(node, ast.BoolOp):
            state: Env = env
            for value in node.values:
                if state is None:
                    break
                self._eval(value, state)
                state = self._when(value, isinstance(node.op, ast.And), state)
            return TOP
        if isinstance(node, _COMPREHENSIONS):
            self._comprehension(node, env)
            return TOP
        if isinstance(node, _SCOPES):
            return TOP
        if isinstance(node, ast.Call):
            return self._call(node, env)
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.expr, ast.keyword)):
                self._eval(child, env)
        return TOP

    def _comprehension(self, node, env: dict) -> None:
        state: Env = {} if isinstance(node, ast.GeneratorExp) else dict(env)     # that one runs later
        for gen in node.generators:
            args = self._range(gen.iter)
            self._eval(gen.iter, state)
            span = self._range_span(args, state)[0] if args else TOP
            self._set(state, _var(gen.target), span, gen.iter if args else None)
            for test in gen.ifs:
                self._eval(test, state)
                state = self._when(test, True, state)
                if state is None:
                    return
        for part in (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,):
            self._eval(part, state)

    def _operator(self, node, op: ast.operator, a: Span, b: Span) -> Span:
        self.steps += 1
        if self.steps > _BUDGET:
            raise _TooMuch
        if isinstance(node, ast.AugAssign):
            self.growth[id(node)] = b
        span = self._result(op, a, b)
        span = -INF if span[0] < -_HUGE else span[0], INF if span[1] > _HUGE else span[1]
        if self.final:
            self.spans[id(node)] = join(self.spans.get(id(node)), span)
            simple = a[0] >= 0 and b[0] > 0              # where C++'s / and % are Python's
            self.divides[id(node)] = self.divides.get(id(node), True) and simple
            shift = a[0] >= 0 and b[0] >= 0 and b[1] < 31
            self.shifts[id(node)] = self.shifts.get(id(node), True) and shift
        return span

    @staticmethod
    def _result(op: ast.operator, a: Span, b: Span) -> Span:
        if isinstance(op, ast.Add):
            return a[0] + b[0], a[1] + b[1]
        if isinstance(op, ast.Sub):
            return a[0] - b[1], a[1] - b[0]
        if isinstance(op, ast.Mult):
            return _product(a, b)
        if isinstance(op, ast.Mod) and b[0] > 0:
            return 0, min(a[1], b[1] - 1) if a[0] >= 0 else b[1] - 1
        if isinstance(op, ast.FloorDiv) and b[0] > 0 and a[0] > -INF and a[1] < INF:
            ends = [x // y if y < INF else (0 if x >= 0 else -1) for x in a for y in b]
            return min(ends), max(ends)
        if a[0] >= 0 and b[0] >= 0:
            if isinstance(op, ast.BitAnd):
                return 0, min(a[1], b[1])
            if isinstance(op, (ast.BitOr, ast.BitXor)) and max(a[1], b[1]) < INF:
                return 0, (1 << max(a[1], b[1]).bit_length()) - 1
            if a[1] < INF and b[1] < 64:
                if isinstance(op, ast.LShift):
                    return a[0] << b[0], a[1] << b[1]
                if isinstance(op, ast.RShift):
                    return a[0] >> b[1], a[1] >> b[0]
        return TOP

    # -- the result --------------------------------------------------------
    def _plain(self, node: ast.AST) -> bool:
        """Does the generator write this as an int?"""
        if isinstance(node, ast.Constant):
            return type(node.value) is int and abs(node.value) <= LIMIT
        if isinstance(node, ast.Name):
            return _var(node) in self.native
        if isinstance(node, ast.UnaryOp):
            return isinstance(node.op, ast.USub) and getattr(node, "op_call", None) is None \
                and not getattr(node, "dynamic", False) and self._plain(node.operand)
        if isinstance(node, ast.IfExp):
            return getattr(node, "const", None) is None and self._is_int(node) \
                and self._plain(node.body) and self._plain(node.orelse)
        if isinstance(node, (ast.BinOp, ast.AugAssign)):
            parts = (node.left, node.right) if isinstance(node, ast.BinOp) else (node.target, node.value)
            if getattr(node, "op_call", None) is not None or getattr(node, "dynamic", False) \
                    or getattr(node, "inplace", False) or not fits(self.spans.get(id(node))):
                return False
            if isinstance(node.op, (ast.FloorDiv, ast.Mod)) and not self.divides.get(id(node)):
                return False
            if isinstance(node.op, (ast.LShift, ast.RShift)) and not self.shifts.get(id(node)):
                return False
            return all(self._plain(p) for p in parts)
        if isinstance(node, ast.Call) and getattr(getattr(node, "call", None), "kind", "") == "func":
            return node.call.target in self.results
        args = self._range(node) if isinstance(node, ast.Call) else None
        return args is not None and all(self._plain(a) for a in args)

    def _settle(self, operators: list[ast.AST]) -> None:
        self.native = {v for v in self.tracked if fits(self.held.get(v))}
        self.results = {f for f in self.known if type_of(f.ret) is INT and self.values.get(f)
                        and fits(self.returned.get(f))}
        while True:                                      # an int can only be made of ints
            out = {v for v in (*self.native, *self.results) if not all(self._plain(n) for n in self.values.get(v, ()))}
            if not out:
                break
            self.native -= out
            self.results -= out
        for node in operators:
            if isinstance(node, (ast.BinOp, ast.AugAssign)):
                node.native = self._plain(node)          # type: ignore[attr-defined]


TOP_TYPE = object()
