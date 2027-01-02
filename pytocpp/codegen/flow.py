"""try, with and match."""
from __future__ import annotations

import ast
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Callable, Optional

from ..model import ClassInfo, FuncInfo, Special, StubClass, VarInfo
from ..types import ANY, BOOL, FLOAT, INT, NONE, STR, Con, InstT, TupleT, Type, Var, type_of
from .analysis import Flow, target_names
from .base import EmitterBase, Frame
from .cpptypes import slot
from .statements import _own_level
from .writer import P_AND, P_ASSIGN, P_OR, P_PRIMARY, Ex, join_code

_EXITS = (ast.Return, ast.Break, ast.Continue)


def contains_yield(body: list[ast.stmt]) -> bool:
    return any(isinstance(n, (ast.Yield, ast.YieldFrom))
               for s in _own_level(body) for n in _own_expressions(s))


def _own_expressions(stmt: ast.stmt):
    stack = [c for c in ast.iter_child_nodes(stmt) if isinstance(c, (ast.expr, ast.withitem))]
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, ast.Lambda):
            stack.extend(ast.iter_child_nodes(node))


@dataclass
class Case:
    """One ``case`` of a match statement, taken apart."""
    node: ast.match_case
    guard: Optional[ast.expr]
    tests: list[str] = field(default_factory=list)
    binds: list[tuple[VarInfo, Ex]] = field(default_factory=list)
    folded: str = ""                # the guard, when it can be part of the test


class FlowMixin(EmitterBase):

    # -- try ---------------------------------------------------------------
    def _s_Try(self, node: ast.Try) -> None:
        if node.finalbody:
            self._finally(node)
        else:
            self._except(node)

    def _finally(self, node: ast.Try) -> None:
        def body() -> None:
            if node.handlers or node.orelse:
                self._except(node)
            else:
                self.block(node.body, node.lineno)

        level = list(_own_level(node.finalbody))
        leaves = any(isinstance(s, ast.Return) for s in level) or any(
            isinstance(s, (ast.Break, ast.Continue)) for s in level
            if not any(isinstance(l, (ast.For, ast.While)) for l in level))
        if leaves or contains_yield(node.finalbody):
            self._inline_finally(node, body)
            return
        name = self.names.fresh("cleanup")
        saved, self.frames = self.frames, []
        self.out.line(f"py::Finally {name}([&] {{")
        with self.out.indent():
            self.block(node.finalbody, self._end_of_try(node))
        self.out.line("});")
        self.frames = saved
        self.guarded(name, body)

    @staticmethod
    def _end_of_try(node: ast.Try) -> int:
        parts = [*node.body, *(s for h in node.handlers for s in h.body), *node.orelse]
        return max(s.end_lineno or 0 for s in parts)

    def guarded(self, name: str, body: Callable[[], None]) -> None:
        """Run ``body``, then ``name.run()`` however the body ends."""
        self.out.line("try {")
        self.frames.append(Frame("cleanup", f"{name}.run();"))
        with self.out.indent():
            body()
        self.frames.pop()
        self.out.line("} catch (...) {")
        self.out.line(f"    {name}.run();")
        self.out.line("    throw;")
        self.out.line("}")
        self.out.line(f"{name}.run();")

    def _inline_finally(self, node: ast.Try, body: Callable[[], None]) -> None:
        """A finally block C++ cannot put into a lambda (it yields or leaves)."""
        name = self.names.fresh("pending")
        frame = Frame("cleanup", "?", label=self.names.fresh("finally"))
        self.out.line(f"std::exception_ptr {name};")
        declared = len(self.out.lines)
        self.out.line(f"int {frame.label}_way = 0;")
        self.out.line("try {")
        self.frames.append(frame)
        with self.out.indent():
            body()
        self.frames.pop()
        self.out.line("} catch (...) {")
        self.out.line(f"    {name} = std::current_exception();")
        self.out.line("}")
        if frame.ways:
            self.out.line(f"{frame.label}:;")
        else:
            del self.out.lines[declared]
        self.block(node.finalbody, self._end_of_try(node))
        self.out.line(f"if ({name}) std::rethrow_exception({name});")
        for i, way in enumerate(frame.ways, 1):
            with self.out.block(f"if ({frame.label}_way == {i})"):
                if way == "return":
                    self._leave(None)
                    self.out.line("co_return;")
                elif way == "break":
                    self._s_Break(ast.Break())
                else:
                    self._s_Continue(ast.Continue())

    def _except(self, node: ast.Try) -> None:
        done = None
        if node.orelse:
            done = self.names.fresh("completed")
            self.out.line(f"bool {done} = false;")
        stored = None
        # C++ allows no co_await in a handler: `yield`, and `return x` of a generator.
        if any(contains_yield(h.body) or self.is_generator() and any(
                isinstance(s, ast.Return) and s.value is not None for s in _own_level(h.body)) for h in node.handlers):
            stored = self.names.fresh("caught")
            self.out.line(f"std::optional<py::Raised> {stored};")
        self.out.line("try {")
        with self.out.indent():
            self.block(node.body, node.lineno)
            if done:
                self.out.line(f"{done} = true;")
        error = self.names.fresh("error")
        anything = len(node.handlers) == 1 and self._catches_all(node.handlers[0]) \
            and not node.handlers[0].name
        saved = self.reraise
        if stored:
            self.reraise = f"throw *{stored};"
            self.out.line(f"}} catch (const py::Raised& {error}) {{")
            self.out.line(f"    {stored} = {error};")
            self.out.line("}")
            with self.out.block(f"if ({stored})"):
                self._handlers(node, f"(*{stored})")
        else:
            self.reraise = "throw;"
            self.out.line(f"}} catch (const py::Raised&{'' if anything else ' ' + error}) {{")
            with self.out.indent():
                self._handlers(node, error)
            self.out.line("}")
        self.reraise = saved
        if done:
            with self.out.block(f"if ({done})"):
                self.block(node.orelse)

    @staticmethod
    def _catches_all(handler: ast.ExceptHandler) -> bool:
        classes = getattr(handler, "exc_classes", None) or []
        return handler.type is None or any(
            isinstance(c, StubClass) and c.name == "BaseException" for c in classes)

    def _handlers(self, node: ast.Try, error: str) -> None:
        opened = False
        for handler in node.handlers:
            info: Optional[VarInfo] = getattr(handler, "info", None)
            used = info is not None and info in self.gen.read
            start = handler.body[0].lineno - 1 if handler.body else handler.lineno
            note = self.gen.comments[self.module].on(handler.lineno, handler.lineno)
            if self._catches_all(handler):
                if opened:
                    self.out.line("} else {")
                    # Another block: C++ does not let the name of an earlier handler's `if` be used again here.
                    with self.out.indent(), self.out.block("") if used else nullcontext():
                        self._handler_body(handler, info, used, f"{error}.exc()", start, note)
                    self.out.line("}")
                else:
                    self._handler_body(handler, info, used, f"{error}.exc()", start, note)
                return
            classes = [c if isinstance(c, ast.expr) else self.class_ref(c)
                       for c in self._class_list(handler.type)]
            word = "} else if" if opened else "if"
            opened = True
            bound = None
            if used and len(classes) == 1 and not info.needs_cell and isinstance(classes[0], str):
                kind = "auto"
                same = slot(info.var)
                if self.types.cpp(same) != f"py::Ref<{classes[0]}>":
                    kind = self.types.cpp(same)
                self.vars.declared.add(info)
                self.out.line(f"{word} ({kind} {info.cpp_name} = {error}.as<{classes[0]}>()) {{")
            else:
                tests = " || ".join(
                    f"{error}.is<{c}>()" if isinstance(c, str)
                    else f"py::catches({error}, {self.value(c, ANY).code})" for c in classes)
                self.out.line(f"{word} ({tests}) {{")
                if used:
                    ty = slot(info.var)
                    bound = f"{error}.exc()"
                    if self.types.cpp(ty) != "py::Ref<py::BaseException>" and ty is not ANY:
                        bound = f"{error}.as<{self.types.cpp(ty)[8:-1]}>()"
            if note is not None:
                self.out.lines[-1] += "  " + note
            with self.out.indent():
                self._handler_body(handler, info, bound is not None, bound or "", start, None)
        self.out.line("} else {")
        self.out.line(f"    {self.reraise}")
        self.out.line("}")

    def _handler_body(self, handler: ast.ExceptHandler, info: Optional[VarInfo], bind: bool,
                      value: str, start: int, note: Optional[str]) -> None:
        if note is not None:
            self.out.line(note)
        if bind:
            ty = self.types.cpp(slot(info.var))
            self.vars.declared.add(info)
            if info.needs_cell:
                self.out.line(f"py::Cell<{ty}> {info.cpp_name}({value});")
            else:
                self.out.line(f"{ty} {info.cpp_name} = {value};")
        self.block(handler.body, start)

    # -- with --------------------------------------------------------------
    def _s_With(self, node: ast.With) -> None:
        managers = getattr(node, "managers", None)
        if managers is None:
            raise self.error("internal: unresolved with statement", node)
        scoped = any(i in self.declarable for item in node.items if item.optional_vars
                     for i in target_names(item.optional_vars))

        def run(index: int) -> None:
            if index == len(node.items):
                self.block(node.body, node.body[0].lineno - 1)
                return
            self._with_item(node.items[index], managers[index], lambda: run(index + 1))

        if scoped:
            fresh = self.declarable
            with self.out.block(""):
                self.declarable = fresh
                run(0)
        else:
            run(0)

    def _with_item(self, item: ast.withitem, manager, body: Callable[[], None]) -> None:
        fresh = set(self.declarable)
        context = self.temp(self.own(item.context_expr), "context")
        leave = self.names.fresh("leave")
        target = item.optional_vars

        def bind(ex: Ex) -> None:
            if target is None:
                self.out.line(f"{ex.code};")
            else:
                self.declarable = fresh
                self.assign_to(target, ex)

        if manager.kind == "contextmanager":
            elem = manager.enter.yield_var
            bind(Ex(f"py::enter_context({context.code})", slot(elem)))
            self._leave_with(leave, f"py::exit_context({context.code}, {{exc}})", True, True, body)
            return
        if manager.kind == "dynamic":
            boxed = self.types.convert(context, ANY, explicit=True).code
            bind(Ex(f"{boxed}.enter()", ANY))
            self._leave_with(leave, f"{boxed}.exit({self.support('type_of')}({{exc}}), {{exc}}, py::None)",
                             True, True, body)
            return
        arrow = "->" if self._is_ref(context.ty) else "."
        if manager.kind == "stub":
            enter, leave_with = manager.enter, manager.exit
            bind(Ex(f"{context.code}{arrow}{enter.cpp}()", slot(self._with_type(item))))
            suppresses = context.ty.cls.name == "suppress"
            args = f"{self.support('type_of')}({{exc}}), {{exc}}, py::None" if suppresses else ""
            self._leave_with(leave, f"{context.code}{arrow}{leave_with.cpp}({args})",
                             suppresses, suppresses, body)
            return
        enter, leave_with = manager.enter, manager.exit
        bind(self.call_result(f"{context.code}->{enter.cpp_name}()", enter))
        params = leave_with.params
        used = any(p.info in self.gen.read for p in params) or leave_with.is_overridden
        type_of_exc = f"{self.support('type_of')}({{exc}})" if used and params else ""
        if used:
            args = self.exit_args(leave_with, [Ex(type_of_exc, ANY), Ex("{exc}", ANY),
                                               Ex("py::None", NONE)])
        else:
            args = [self._no_value(p.info.var) for p in params if p.kind in ("pos", "vararg")][:3]
        self._leave_with(leave, f"{context.code}->{leave_with.cpp_name}({', '.join(args)})",
                         used, type_of(leave_with.ret) is not NONE, body,
                         slot(leave_with.ret))

    def exit_args(self, func: FuncInfo, values: list[Ex]) -> list[str]:
        """The three arguments of __exit__(self, kind, *rest)."""
        args = []
        for param in func.params:
            if param.kind == "vararg":
                ty = type_of(param.info.var)
                items = [self.types.convert(v, type_of(ty.args[0])).code for v in values]
                args.append(f"{self.types.cpp(ty)}{{{', '.join(items)}}}" if items
                            else f"{self.types.cpp(ty)}::make()")
                break
            if param.kind == "pos" and values:
                args.append(self.types.convert(values.pop(0), param.info.var).code)
        return args

    def _no_value(self, var: Var) -> str:
        return self.types.convert(Ex("py::None", NONE), var).code

    def _with_type(self, item: ast.withitem) -> Type:
        found = getattr(item, "enter_ty", None)
        return ANY if found is None else type_of(found)

    def _leave_with(self, name: str, call: str, needs_exception: bool, suppresses: bool,
                    body: Callable[[], None], result: Type = BOOL) -> None:
        """Leave a context manager on every way out of ``body``."""
        if not needs_exception and not suppresses:
            self.out.line(f"py::Finally {name}([&] {{ {call}; }});")
            self.guarded(name, body)
            return
        exc = self.names.fresh("exc")
        call = call.replace("{exc}", exc)
        self.out.line(f"py::Any {exc};")
        if suppresses:
            swallowed = self.names.fresh("swallowed")
            test = self.truthy(Ex(call, result)).code
            self.out.line(f"bool {swallowed} = false;")
            self.out.line(f"py::Finally {name}([&] {{ {swallowed} = {test}; }});")
        else:
            self.out.line(f"py::Finally {name}([&] {{ {call}; }});")
        error = self.names.fresh("error")
        self.out.line("try {")
        self.frames.append(Frame("cleanup", f"{name}.run();"))
        with self.out.indent():
            body()
        self.frames.pop()
        self.out.line(f"}} catch (const py::Raised& {error}) {{")
        self.out.line(f"    {exc} = {error}.exc();")
        self.out.line(f"    {name}.run();")
        self.out.line(f"    if (!{swallowed}) throw;" if suppresses else "    throw;")
        self.out.line("}")
        self.out.line(f"{name}.run();")

    # -- match -------------------------------------------------------------
    def _s_Match(self, node: ast.Match) -> None:
        subject = self.own(node.subject)
        if not isinstance(node.subject, ast.Name) or subject.code != getattr(
                node.subject, "id", ""):
            subject = self.temp(self.types.convert(subject, subject.ty, explicit=subject.raw),
                                "subject")
        cases = [self._read_case(case, subject) for case in node.cases]
        chained = all(c.guard is None or c.folded for c in cases)
        leaves = [Flow([]).run(c.node.body) is None for c in cases]
        flag = None
        if not chained and not all(leaves[:-1]):
            flag = self.names.fresh("matched")
            self.out.line(f"bool {flag} = false;")
        for index, case in enumerate(cases):
            tests = [*case.tests, *([case.folded] if case.folded else [])]
            if flag and index:
                tests.insert(0, f"!{flag}")
            always = not tests
            head = f"if ({' && '.join(tests)}) {{" if tests else "{"
            if chained and index:
                head = "} else " + head
            self.out.line(head)
            with self.out.indent():
                self._case_body(case, flag)
            if not chained:
                self.out.line("}")
            if always and (case.guard is None or chained):
                break
        if chained:
            self.out.line("}")

    def _read_case(self, case: ast.match_case, subject: Ex) -> "Case":
        out = Case(case, case.guard)
        self._pattern(case.pattern, subject, out.tests, out.binds)
        bound = {info for info, _ in out.binds}
        if case.guard is None or bound & {n.sym for n in ast.walk(case.guard) if isinstance(
                n, ast.Name) and isinstance(getattr(n, "sym", None), VarInfo)}:
            return out
        with self.capture() as buffer:          # the guard can join the test
            test = self.truth(case.guard)
        if not buffer.lines:
            out.folded = test.paren(P_AND)
        return out

    def _case_body(self, case: "Case", flag: Optional[str]) -> None:
        self.declarable = set(self.placement.at.get(id(case.node), ()))
        self.vars.declared = set()
        for info, value in case.binds:
            self.bind_name(info, value)
        start = max(case.node.pattern.lineno, case.node.body[0].lineno - 1)
        guarded = case.guard is not None and not case.folded
        if guarded:
            self.out.line(f"if ({self.truth(case.guard).code}) {{")
        with self.out.indent() if guarded else nullcontext():
            if flag:
                self.out.line(f"{flag} = true;")
            self.block(case.node.body, start)
        if guarded:
            self.out.line("}")

    def _pattern(self, node: ast.pattern, subject: Ex, tests: list[str],
                 binds: list[tuple[VarInfo, Ex]]) -> None:
        """Conditions and bindings of one pattern; tests run left to right."""
        if isinstance(node, ast.MatchAs):
            if node.pattern is not None:
                subject = self._narrowed(node.pattern, subject, tests, binds)
            if node.name:
                binds.append((node.info, subject))
        elif isinstance(node, ast.MatchValue):
            value = self.own(node.value)
            if subject.ty in (INT, FLOAT, STR) and self.types.same(subject.ty, value.ty):
                tests.append(f"{subject.code} == {value.code}")
            else:
                tests.append(f"py::eq({subject.code}, {value.code})")
        elif isinstance(node, ast.MatchSingleton):
            tests.append(f"py::is_none({subject.code})" if node.value is None else
                         f"py::is_({subject.code}, {'true' if node.value else 'false'})")
        elif isinstance(node, ast.MatchOr):
            choices: list[str] = []
            values: dict[VarInfo, list[Ex]] = {}              # one per choice
            for choice in node.patterns:
                inner: list[str] = []
                names: list = []
                self._pattern(choice, subject, inner, names)
                for info, value in names:
                    values.setdefault(info, []).append(value)
                choices.append(" && ".join(inner))
            wrapped = [f"({c})" if " && " in c else c for c in choices]
            if all(choices):
                tests.append(f"({' || '.join(wrapped)})")
            for info, found in values.items():                # the first choice that fits decides
                *first, last = [self.types.convert(v, info.var, explicit=True).code for v in found]
                code = "".join(f"{c} ? {v} : " for c, v in zip(wrapped, first)) + last
                binds.append((info, Ex(code, slot(info.var), P_ASSIGN if first else P_PRIMARY)))
        elif isinstance(node, ast.MatchSequence):
            self._sequence_pattern(node, subject, tests, binds)
        elif isinstance(node, ast.MatchMapping):
            self._mapping_pattern(node, subject, tests, binds)
        elif isinstance(node, ast.MatchClass):
            self._narrowed(node, subject, tests, binds)
        else:
            raise self.error("this pattern is not supported", node)

    def _narrowed(self, node: ast.pattern, subject: Ex, tests: list[str], binds: list) -> Ex:
        """Match ``node``; the result is the subject with the type the pattern proves."""
        if not isinstance(node, ast.MatchClass):
            self._pattern(node, subject, tests, binds)
            return subject
        cls = getattr(node.cls, "sym", None)
        if not isinstance(cls, (ClassInfo, StubClass, Special)):
            raise self.error("the class in this pattern is unknown", node)
        test = self.instance_test(subject, cls, node)
        if test.code != "true":
            tests.append(test.code)
        if isinstance(cls, Special) or not cls.is_stub and cls.is_protocol:
            return subject
        ty: Type = InstT(cls) if not cls.is_stub else self.boxed_type(cls, node)
        if cls.is_stub and isinstance(subject.ty, Con) and subject.ty.cls is cls:
            ty = subject.ty
        if cls.is_stub and self.gen.program.has_value_enums(cls.name):
            ty = subject.ty                                   # `case str(x)`: x may be a StrEnum member
        narrowed = self.types.convert(subject, ty)
        fields = list(zip(node.kwd_attrs, node.kwd_patterns))
        if node.patterns:
            if cls.is_stub:
                if len(node.patterns) != 1:
                    raise self.error(f"{cls.name}() accepts one positional pattern", node)
                self._pattern(node.patterns[0], narrowed, tests, binds)
            else:
                names = self._match_args(cls, node)
                if len(node.patterns) > len(names):
                    raise self.error(f"{cls.name}() accepts {len(names)} positional patterns", node)
                fields = [*zip(names, node.patterns), *fields]
        for name, pattern in fields:
            found = cls.lookup(name) if not cls.is_stub else None
            if found is None or found[1] == "method":
                raise self.error(f"'{cls.name}' has no attribute '{name}'", pattern)
            _, kind, info = found
            target = f"{narrowed.paren(P_PRIMARY)}->"
            if kind == "property":
                part = self.call_result(f"{target}{info.name}()", info.getter)
            else:
                part = Ex(f"{target}{info.cpp_name}", slot(info.var))
            self._pattern(pattern, part, tests, binds)
        return narrowed

    def _match_args(self, cls: ClassInfo, node: ast.AST) -> list[str]:
        for base in cls.mro:
            if base.is_stub:
                continue
            info = base.class_attrs.get("__match_args__")
            if info is not None and isinstance(info.default, ast.Tuple):
                return [e.value for e in info.default.elts]
            if base.is_dataclass or base.is_namedtuple:
                return [p.name for p in base.dataclass_fields if p.init and p.kind == "pos"]
        raise self.error(f"{cls.name}() accepts no positional patterns", node)

    @staticmethod
    def _inside(node: ast.pattern, subject: Ex, tests: list[str]) -> Ex:
        """The list or dict in an object whose class is based on one."""
        contents = getattr(node, "contents", None)
        if contents is None or not isinstance(subject.ty, InstT):
            return subject
        tests.append(f"!py::is_none({subject.code})")
        return Ex(f"{subject.paren(P_PRIMARY)}->_contents", contents)

    def _sequence_pattern(self, node: ast.MatchSequence, subject: Ex, tests: list[str],
                          binds: list) -> None:
        subject = self._inside(node, subject, tests)
        patterns = node.patterns
        star = next((i for i, p in enumerate(patterns) if isinstance(p, ast.MatchStar)), None)
        ty = subject.ty
        if isinstance(ty, TupleT) and star is None:
            if len(ty.elems) != len(patterns):
                tests.append("false")
                return
            for i, (pattern, elem) in enumerate(zip(patterns, ty.elems)):
                self._pattern(pattern, Ex(f"py::get<{i}>({subject.code})", slot(elem)), tests, binds)
            return
        known = isinstance(ty, TupleT) or (isinstance(ty, Con) and ty.cls.name in ("list", "tuple"))
        if not known:
            if ty is not ANY:
                raise self.error(f"a sequence pattern cannot match a value of type {ty!r}", node)
            tests.append(f"({subject.code}.is<py::List<py::Any>>() || "
                         f"{subject.code}.is<py::VTuple<py::Any>>())")
        elif isinstance(ty, Con):
            tests.append(f"!py::is_none({subject.code})")
        count = len(patterns) - (star is not None)
        tests.append(f"py::len({subject.code}) {'==' if star is None else '>='} {count}")
        elem = self.element_of(ty, node)
        for i, pattern in enumerate(patterns):
            if star is not None and i == star:
                if pattern.name:
                    end = f"{i - count}" if i < count else "py::None"
                    ty_list = Con(self._list_class(node), (Var(elem),))
                    code = f"{self.types.cpp(ty_list)}::make({subject.code}.slice({i}, {end}))"
                    binds.append((pattern.info, Ex(code, ty_list)))
                continue
            index = i if star is None or i < star else i - len(patterns)
            self._pattern(pattern, Ex(f"py::index({subject.code}, {index})", elem), tests, binds)

    def _mapping_pattern(self, node: ast.MatchMapping, subject: Ex, tests: list[str],
                         binds: list) -> None:
        subject = self._inside(node, subject, tests)
        ty = subject.ty
        if ty is ANY:
            tests.append(f"{subject.code}.is<py::Dict<py::Any, py::Any>>()")
        elif not self._is_dict(ty):
            raise self.error(f"a mapping pattern cannot match a value of type {ty!r}", node)
        else:
            tests.append(f"!py::is_none({subject.code})")
        elem = self._element_type(ty, ANY)
        for key, pattern in zip(node.keys, node.patterns):
            code = self.own(key).code
            tests.append(f"py::contains({subject.code}, {code})")
            self._pattern(pattern, Ex(f"{subject.code}[{code}]", elem), tests, binds)
        if node.rest:
            rest = slot(node.info.var)
            name = self.names.fresh("others")
            drop = [f"{name}.del_({self.own(key).code});" for key in node.keys]
            code = join_code("[&] {", [f"auto {name} = {self.types.cpp(rest)}::make({subject.code});",
                                       *drop, f"return {name};"], "}()")
            binds.append((node.info, Ex(code, rest)))


__all__ = ["FlowMixin", "FuncInfo", "P_AND", "P_OR"]
