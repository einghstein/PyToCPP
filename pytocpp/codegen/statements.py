"""Statements, except for assignments (assign.py) and exception flow (flow.py)."""
from __future__ import annotations

import ast
import re
from typing import Optional

from ..errors import TranslateError
from ..model import ClassInfo, FuncInfo, ModuleInfo, StubClass, VarInfo
from ..types import ANY, NONE, InstT, type_of
from .analysis import FUNCTIONS, Placement, is_true, yields
from .base import EmitterBase, Frame
from .bridges import BINARY
from .writer import INDENT
from .writer import P_OR, Ex, Writer


def _own_level(body: list[ast.stmt]):
    """Statements of this function, not those of nested functions."""
    for stmt in body:
        yield stmt
        if isinstance(stmt, (*FUNCTIONS, ast.ClassDef)):
            continue
        for name in ("body", "orelse", "finalbody"):
            yield from _own_level(getattr(stmt, name, []) or [])
        for part in [*getattr(stmt, "handlers", []), *getattr(stmt, "cases", [])]:
            yield from _own_level(part.body)


def has_break(body: list[ast.stmt]) -> bool:
    """Is there a `break` that belongs to the loop with this body?"""
    for stmt in body:
        if isinstance(stmt, ast.Break):
            return True
        if isinstance(stmt, (*FUNCTIONS, ast.ClassDef)):
            continue
        inner = [getattr(stmt, "orelse", []) or []]
        if not isinstance(stmt, (ast.For, ast.While)):
            inner += [getattr(stmt, "body", []) or [], getattr(stmt, "finalbody", []) or []]
            inner += [p.body for p in [*getattr(stmt, "handlers", []), *getattr(stmt, "cases", [])]]
        if any(has_break(b) for b in inner):
            return True
    return False


_LEAVING = (ast.Return, ast.Raise, ast.Break, ast.Continue, ast.FunctionDef, ast.ClassDef)


class StatementMixin(EmitterBase):

    placement: Placement
    last_line: int                      # source line of what was emitted last

    # -- blocks ------------------------------------------------------------
    def block(self, body: list[ast.stmt], start: Optional[int] = None) -> None:
        """Statements with the comments between them."""
        if start is not None:
            self.last_line = start
        for stmt in body:
            if not getattr(stmt, "skip", False):
                self.statement(stmt)
        if body:
            comments = self.gen.comments[self.module]
            end = body[-1].end_lineno or self.last_line
            for text in comments.after(max(end, self.last_line), body[-1].col_offset):
                self.out.line(text)
            self.last_line = max(self.last_line, end)

    @staticmethod
    def _walrus_names(node: ast.stmt) -> set:
        """Variables that := binds in this statement, nested blocks left out."""
        parts = [v for name, v in ast.iter_fields(node)
                 if name not in ("body", "orelse", "handlers", "finalbody", "cases")]
        nodes = [n for p in parts for n in (p if isinstance(p, list) else [p])
                 if isinstance(n, ast.AST)]
        return {n.target.sym for root in nodes for n in ast.walk(root)
                if isinstance(n, ast.NamedExpr)}

    def _suspends(self, node: ast.stmt) -> bool:
        """Does the C++ of this statement, without those inside it, get a co_yield or co_await?"""
        if not self.is_generator():
            return False
        return isinstance(node, ast.Return) or any(
            self._suspends(n) if isinstance(node, ast.If) and isinstance(n, ast.If) and n in node.orelse
            else not isinstance(n, ast.stmt) and yields(n) for n in ast.iter_child_nodes(node))

    def statement(self, node: ast.stmt) -> None:
        handler = getattr(self, "_s_" + type(node).__name__, None)
        if handler is None:
            raise self.error(f"{type(node).__name__} statements are not supported", node)
        comments = self.gen.comments[self.module]
        first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
        rows = [r for r in comments.own if self.last_line < r < first]
        if self.last_line and min([first, *rows]) - self.last_line > 1:
            self.out.blank()
        for text in comments.before(self.last_line + 1, first - 1):
            self.out.line(text)
        for info in self.placement.before.get(id(node), []):
            self.declare(info)
        saved, walrus, declared = self.declarable, self.walrus, self.vars.declared
        self.vars.declared = set()
        self.declarable = self.placement.at.get(id(node), set())
        self.walrus = self._walrus_names(node)
        mark = len(self.out.lines)
        suspends, self.suspends = self.suspends, self._suspends(node)
        try:
            handler(node)
        except TranslateError as error:
            if error.path is None:
                error.path = self.module.path
            raise
        if "_weakref" in self.gen.program.stub_modules and not isinstance(node, _LEAVING):
            self._drop_temporaries(mark)
        self.suspends = suspends
        self.declarable, self.walrus, self.vars.declared = saved, walrus, declared
        self._trailing_comment(node, mark)
        self.last_line = max(self.last_line, node.end_lineno or 0)

    def _trailing_comment(self, node: ast.stmt, mark: int) -> None:
        body = getattr(node, "body", None) or [c for c in getattr(node, "cases", [])
                                               for c in c.body]
        last = body[0].lineno - 1 if body and body[0].lineno > node.lineno else node.end_lineno
        text = self.gen.comments[self.module].on(node.lineno, last or node.lineno)
        if text is None:
            return
        emitted = self.out.lines[mark:]
        if not emitted:
            self.out.line(text)
            return
        index = len(emitted) - 1
        if body:
            index = next((i for i, l in enumerate(emitted) if l.endswith("{")), index)
        self.out.lines[mark + index] += "  " + text

    # -- simple statements -------------------------------------------------
    def _s_Pass(self, node: ast.stmt) -> None:
        pass

    _s_Global = _s_Nonlocal = _s_TypeAlias = _s_Pass

    def _drop_temporaries(self, mark: int) -> None:
        """What a statement only needed for itself dies with it: weak references can tell."""
        start = re.compile(INDENT * self.out.depth + r"(?=\S)(?!return|co_return)[\w:<>, ]+ (tmp\d*) = ")
        names = [m[1] for line in self.out.lines[mark:] if (m := start.match(line))]
        if names:
            self.out.line(f"py::drop({', '.join(names)});")

    def _s_Expr(self, node: ast.Expr) -> None:
        value = node.value
        if isinstance(value, ast.Constant):
            return
        ex = self.expr(value)
        call = isinstance(value, (ast.Call, ast.Yield, ast.YieldFrom, ast.NamedExpr, ast.ListComp,
                                  ast.SetComp, ast.DictComp))
        if ex.code == "py::None":
            return
        if re.match(r"py::Any\(\w+(\[.*\])*\)\(", ex.code):
            call = False                    # C++ would read it as a declaration
        self.out.line(f"{ex.code};" if ex.void or call else f"static_cast<void>({ex.code});")

    def _returned(self, value: ast.expr) -> str:
        """`return x` of a generator; whoever awaits a coroutine relies on one type."""
        func = self.func
        ty = type_of(func.gen_return_var) if func is not None and func.is_coroutine else ANY
        if ty is ANY:
            return self.value(value, ANY).code
        return self.types.convert(self.value(value, ty, explicit=True), ANY, explicit=True).code

    def _s_Return(self, node: ast.Return) -> None:
        func = self.func
        value = node.value
        if func is None:
            raise self.error("return outside a function", node)
        if self.is_generator():
            if value is not None and not (isinstance(value, ast.Constant) and value.value is None):
                self.out.line(f"co_await py::gen_return({self._returned(value)});")
            self._leave(None)
            self.out.line("co_return;")
            return
        if isinstance(value, ast.Name) and value.id == "NotImplemented":
            self.not_implemented(node)
            return
        ret = type_of(func.ret)
        if ret is NONE:
            if value is not None:
                self._discard(value)
            self._leave(None)
            self.out.line("return;")
            return
        if value is None:
            ex = self.types.convert(Ex("py::None", NONE), ret)
        elif isinstance(value, (ast.ListComp, ast.SetComp, ast.DictComp)) \
                and self.types.same(self.ty(value), ret):
            name = self.names.fresh("result")
            self.fill(value, name, self.ty(value))
            ex = Ex(name, ret)
        else:
            ex = self.value(value, ret)
        ex = self._as_result(func, ex)
        cleanup = any(f.kind == "cleanup" for f in self.frames)
        if cleanup and not isinstance(value, ast.Constant) and not ex.code.startswith("result"):
            ex = self.temp(ex if ex.native else self.types.convert(ex, ret, explicit=ex.raw), "result")
        self._leave(None)
        self.out.line(f"return {ex.code};")

    def _discard(self, value: ast.expr) -> None:
        ex = self.expr(value)
        if ex.void or isinstance(value, ast.Call):
            self.out.line(f"{ex.code};")

    def not_implemented(self, node: ast.AST) -> None:
        """``return NotImplemented``: what the operator does when nobody handles it."""
        func = self.func
        orders = {"__lt__": "<", "__le__": "<=", "__gt__": ">", "__ge__": ">="}
        name = func.name if func is not None else ""
        if name in ("__eq__", "__ne__") and func.params:
            other = func.params[0].info.cpp_name
            same = f"py::is_({self._self_code()}, {other})"
            self._leave(None)
            self.out.line(f"return {'!' if name == '__ne__' else ''}{same};")
            return
        base = name.strip("_")
        reflected = base not in BINARY and base[:1] in ("r", "i") and base[1:] in BINARY
        key = base[1:] if reflected else base
        if (name not in orders and key not in BINARY) or not func.params:
            raise self.error("NotImplemented can only be returned by comparison and arithmetic "
                             "methods", node)
        mine, other = self._self_code(), func.params[0].info.cpp_name
        if name not in orders:                                # the wording depends on both values
            if reflected and base[0] == "r":
                mine, other = other, mine
            in_place = ", true" if reflected and base[0] == "i" else ""
            self.out.line(f"py::refuse(py::BinOp::{BINARY[key]}, {mine}, {other}{in_place});")
            return
        text = f"'{orders[name]}' not supported between instances of '{{}}' and '{{}}'"
        mine, other = f"py::type_name({mine})", f"py::type_name({other})"
        self.out.line(f'py::raise(py::make<py::TypeError>(py::fmt("{text}", {mine}, {other})));')

    def _self_code(self) -> str:
        return "py::self(this)" if self.self_expr == "this" else self.self_expr

    def _s_Raise(self, node: ast.Raise) -> None:
        if node.exc is None:
            if self.reraise is None:
                raise self.error("`raise` without an exception outside an except block is not "
                                 "supported", node)
            self.out.line(self.reraise)
            return
        ex = self._exception(node.exc)
        if node.cause is not None:
            cause = self.own(node.cause) if not self._is_class(node.cause) \
                else self._exception(node.cause)
            self.out.line(f"py::raise({ex.code}, {cause.code});")
            return
        self.out.line(f"py::raise({ex.code});")

    reraise: Optional[str]

    @staticmethod
    def _is_class(node: ast.expr) -> bool:
        return isinstance(getattr(node, "sym", None), (ClassInfo, StubClass))

    def _exception(self, node: ast.expr) -> Ex:
        """``raise ValueError`` creates the instance."""
        if self._is_class(node):
            return Ex(f"py::make<{self.class_ref(node.sym)}>()", ANY)
        ex = self.own(node)
        if isinstance(ex.ty, InstT) and not ex.ty.cls.is_exception:
            return self.types.convert(ex, ANY, explicit=True)
        return ex

    def _s_Assert(self, node: ast.Assert) -> None:
        test = self.negate(self.truth(node.test))
        with self.capture() as buffer:
            args = self.own(node.msg).code if node.msg is not None else ""
        line = f"py::throw_new<py::AssertionError>({args});"
        if buffer.lines:
            with self.out.block(f"if ({test.code})"):
                self.out.extend(buffer.lines)
                self.out.line(line)
        else:
            self.out.line(f"if ({test.code}) {line}")

    def _s_Import(self, node: ast.stmt) -> None:
        for module in self.imported_modules(node):
            self.out.line(f"{self.gen.qualify(module.cpp_namespace, 'py_init', self.module.cpp_namespace)}();")

    _s_ImportFrom = _s_Import

    def imported_modules(self, node: ast.stmt) -> list[ModuleInfo]:
        """User modules this statement runs, packages before their submodules."""
        wanted: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        else:
            base = node.module or ""
            if node.level:
                parts = self.module.name.split(".")
                keep = len(parts) - node.level + (1 if self.module.is_package else 0)
                base = ".".join([*parts[:keep], *([node.module] if node.module else [])])
            names = [base] if base else []
            names += [f"{base}.{a.name}" if base else a.name for a in node.names]
        for name in names:
            parts = name.split(".")
            wanted += [".".join(parts[:i + 1]) for i in range(len(parts))]
        known = {m.name: m for m in self.gen.program.modules if not m.is_main}
        return [known[n] for n in dict.fromkeys(wanted) if n in known and known[n] is not
                self.module]

    def _s_FunctionDef(self, node: ast.FunctionDef) -> None:
        if not hasattr(node, "func"):
            return
        func: FuncInfo = node.func
        if func.kind == "nested":
            self.nested_def(node)
        else:
            self.define_at_runtime(func, node)

    def _s_ClassDef(self, node: ast.ClassDef) -> None:
        self.class_statement(node.cls)

    # -- if ----------------------------------------------------------------
    def _s_If(self, node: ast.If) -> None:
        const = getattr(node, "const", None)
        if const is not None:
            self.block(node.body if const else node.orelse, node.lineno)
            return
        test = self.truth(node.test)
        self.out.line(f"if ({test.code}) {{")
        self._if_body(node.body, node.body[0].lineno - 1)
        self._orelse(node)

    def _if_body(self, body: list[ast.stmt], start: int) -> None:
        with self.out.indent():
            self.block(body, start)
        while self.out.lines and not self.out.lines[-1]:
            self.out.lines.pop()

    def _orelse(self, node: ast.If) -> None:
        orelse = node.orelse
        while orelse:
            nested = orelse[0]
            if len(orelse) == 1 and isinstance(nested, ast.If) \
                    and getattr(nested, "const", None) is None \
                    and not self.placement.before.get(id(nested)):
                with self.capture() as buffer:
                    test = self.truth(nested.test)
                if not buffer.lines:
                    self.out.line(f"}} else if ({test.code}) {{")
                    note = self.gen.comments[self.module].on(nested.lineno, nested.lineno)
                    if note is not None:
                        self.out.lines[-1] += "  " + note
                    self._if_body(nested.body, self._after_header(nested))
                    orelse = nested.orelse
                    continue
            self.out.line("} else {")
            self._if_body(orelse, self.last_line)
            break
        self.out.line("}")

    @staticmethod
    def _after_header(node) -> int:
        return max(node.lineno, node.body[0].lineno - 1) if node.body else node.lineno

    # -- loops -------------------------------------------------------------
    def _loop_body(self, node, prologue=None) -> None:
        with self.out.indent():
            if self.gen.program.uses_threads:
                self.out.line("py::gil_check();")
            if prologue is not None:
                prologue()
            # Comments between the header and the first statement belong to the body.
            self.block(node.body, node.lineno)
        while self.out.lines and not self.out.lines[-1]:
            self.out.lines.pop()
        self.out.line("}")

    def _run_loop(self, node, emit) -> None:
        """Emit a loop and its else clause."""
        flag = None
        if node.orelse and has_break(node.body):
            flag = self.names.fresh("found")
            self.out.line(f"bool {flag} = false;")
        self.frames.append(Frame("loop", broke=flag))
        emit()
        self.frames.pop()
        if not node.orelse:
            return
        if flag is None:
            self.block(node.orelse)
            return
        with self.out.block(f"if (!{flag})"):
            self.block(node.orelse)

    def _s_For(self, node: ast.For) -> None:
        prologue = None
        header = self.counting_loop(node)
        if header is None:
            iterable = self.loop_source(node.iter, self._native_target(node.target))
            header, prologue = self.loop_header(node.target, iterable, node.elem_ty, self.is_fresh)

        def emit() -> None:
            self.out.line(header + " {")
            self._loop_body(node, prologue)

        self._run_loop(node, emit)

    def _s_While(self, node: ast.While) -> None:
        with self.capture() as buffer:
            test = self.truth(node.test)

        def emit() -> None:
            if not buffer.lines:
                self.out.line(f"while ({'true' if is_true(node.test) else test.code}) {{")
                self._loop_body(node)
                return
            self.out.line("while (true) {")

            def check() -> None:
                self.out.extend(buffer.lines)
                self.out.line(f"if ({self.negate(test).code}) break;")

            self._loop_body(node, check)

        self._run_loop(node, emit)

    def _leave(self, until: Optional[str], way: str = "return") -> None:
        """Run the cleanups an early exit passes, innermost first."""
        for frame in reversed(self.frames):
            if frame.kind == until:
                break
            if frame.label and (way != "return" or self.is_generator()):    # _inline_finally() goes on from there
                if way not in frame.ways:
                    frame.ways.append(way)
                self.out.line(f"{frame.label}_way = {frame.ways.index(way) + 1};")
                self.out.line(f"goto {frame.label};")
                return
            if frame.exit_code == "?":
                raise self.error("leaving a `finally` block this way is not supported",
                                 self.func.node if self.func else None)
            if frame.exit_code:
                self.out.line(frame.exit_code)

    def _s_Break(self, node: ast.Break) -> None:
        self._leave("loop", "break")
        loop = next((f for f in reversed(self.frames) if f.kind == "loop"), None)
        if loop is None:
            raise self.error("break out of a `finally` block is not supported", node)
        if loop.broke:
            self.out.line(f"{loop.broke} = true;")
        self.out.line("break;")

    def _s_Continue(self, node: ast.Continue) -> None:
        self._leave("loop", "continue")
        if not any(f.kind == "loop" for f in self.frames):
            raise self.error("continue in a `finally` block is not supported", node)
        self.out.line("continue;")


__all__ = ["StatementMixin", "Writer", "P_OR", "VarInfo"]
