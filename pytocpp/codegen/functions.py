"""Function bodies, signatures and definitions."""
from __future__ import annotations

import ast
from typing import Optional

from ..model import ClassInfo, FuncInfo, ParamInfo, VarInfo
from ..types import ANY, NONE, FuncT, type_of
from .analysis import Placement, builds_table
from .base import EmitterBase
from .comments import docstring_lines, without_docstring
from .cpptypes import slot
from .writer import Ex, Writer, join_code

WIDTH = 100


def wrap_signature(head: str, params: list[str], tail: str) -> str:
    """``head(params)tail`` on one line, or one parameter per line."""
    line = f"{head}({', '.join(params)}){tail}"
    if len(line) <= WIDTH or not params:
        return line
    inner = ",\n".join("    " + p for p in params)
    return f"{head}(\n{inner}){tail}"


class FunctionMixin(EmitterBase):

    # -- bodies ------------------------------------------------------------
    def analyse(self, body: list[ast.stmt], owner: Optional[FuncInfo]) -> None:
        """Find declaration places for the variables of this body."""
        from .analysis import Refs
        found = [v for v in Refs().of_all(body)
                 if not v.is_comp and (v.kind == "local" and v.owner is owner if owner is not None
                                       else (self.gen.is_local_global(v) or v.kind == "local"
                                             and not isinstance(v.owner, FuncInfo)))]

        def position(info: VarInfo) -> tuple:
            return (getattr(info.node, "lineno", 0), getattr(info.node, "col_offset", 0), info.name)

        self.placement = Placement(body, sorted(found, key=position), lambda v: v.needs_cell)
        for info in sorted(self.placement.maybe_unbound, key=position):
            self.vars.flags[info] = self.names.fresh(f"{info.cpp_name}_bound")

    def function_body(self, func: FuncInfo) -> list[str]:
        """The statements of ``func``, without prologue for parameters."""
        body = without_docstring(func.body)
        self.analyse(body, func)
        start = func.node.lineno
        if func.body and len(body) != len(func.body):
            start = func.body[0].end_lineno or start            # the docstring
        elif not isinstance(func.node, ast.Lambda):
            signature = [*func.node.args.args, *func.node.args.kwonlyargs, *func.node.args.defaults,
                         func.node.returns]
            start = max([start, *(n.end_lineno or 0 for n in signature if n is not None)])
        with self.capture() as buffer:
            self.block(body, start if body else None)
            if not body and func.body:
                self.last_line = func.body[-1].end_lineno or 0
            if self.placement.falls_through and not func.is_generator:
                ret = type_of(func.ret)
                if ret is not NONE:
                    ex = self.types.convert(Ex("py::None", NONE), ret)
                    self.out.line(f"return {self._as_result(func, ex).code};")
            elif func.is_generator and not any("co_" in line for line in buffer.lines):
                self.out.line("co_return;")
        while buffer.lines and not buffer.lines[-1]:
            buffer.lines.pop()
        while buffer.lines and not buffer.lines[0]:
            buffer.lines.pop(0)
        return buffer.lines

    # -- signatures --------------------------------------------------------
    def declaration_params(self, func: FuncInfo) -> list[str]:
        """Parameters of a prototype, with default values."""
        with_default = self.default_suffix(func)
        out = []
        for param in func.params:
            tail = f" = {self.default_text(func, param)}" if param in with_default else ""
            out.append(f"{self.types.variable(param.info)} {param.info.cpp_name}{tail}")
        return out

    def prototype(self, func: FuncInfo) -> str:
        return wrap_signature(f"{self.return_type(func)} {func.cpp_name}",
                              self.declaration_params(func), ";")

    def definition(self, func: FuncInfo, out: Writer, owner: str = "",
                   defaults: bool = True) -> None:
        """A function or method with its body."""
        if func.cache:
            self._cached_definition(func, out, owner, defaults)
            return
        params, prologue = self.param_list(func, defaults=defaults)
        lines = [*prologue, *self._body_lines(func)]
        if self.gen.effects.holds_itself(func):
            lines.insert(0, f"const auto {self.names.fresh('alive')} = py::self(this);")
        if self.gen.program.uses_threads and self._calls_itself(func) and not func.is_generator:
            lines.insert(0, "py::gil_check();")
        head = f"{self.return_type(func)} {owner}{func.cpp_name}"
        if not func.is_generator and isinstance(func.node, ast.FunctionDef) and builds_table(func.body):
            head = f"PYRT_TABLE {head}"
        self._write(out, wrap_signature(head, params, " {"), lines)

    @staticmethod
    def _write(out: Writer, header: str, lines: list[str]) -> None:
        if not lines:
            out.line(header[:-1] + "{}")
            return
        out.line(header)
        with out.indent():
            out.extend(lines)
        out.line("}")

    @staticmethod
    def _calls_itself(func: FuncInfo) -> bool:
        """Recursion without a loop would keep the GIL until it returns."""
        return any(getattr(getattr(n, "call", None), "target", None) is func
                   for s in func.body for n in ast.walk(s))

    def _body_lines(self, func: FuncInfo) -> list[str]:
        if not func.is_generator or func.cls is None or func.kind in ("staticmethod", "function"):
            return self.function_body(func)
        # A generator method outlives the call: the coroutine keeps `self` alive.
        child, params, args = self._detached(func.node.body, set(func.locals.values()))
        child.func = func
        if not params:
            return self.function_body(func)
        own, prologue = child.param_list(func, defaults=False)
        names = [p.split()[-1] for p in own]
        head = f"return []({', '.join([*params, *own])}) -> {self.return_type(func)} {{"
        lines = [*prologue, *child.function_body(func)]
        return join_code(head, lines, f"}}({', '.join([*args, *names])});").split("\n")

    def _cached_definition(self, func: FuncInfo, out: Writer, owner: str, defaults: bool) -> None:
        """@cache: the runtime's Memo keeps the results."""
        params, prologue = self.param_list(func, defaults=defaults)
        lines = self.cached_body(func, self.cache_name(func), [*prologue, *self.function_body(func)])
        head = f"{self.return_type(func)} {owner}{func.cpp_name}"
        self._write(out, wrap_signature(head, params, " {"), lines)

    def cached_body(self, func: FuncInfo, memo: str, lines: list[str]) -> list[str]:
        """``return memo([&] { body }, arguments);``"""
        if func.is_generator or any(p.kind == "kwarg" for p in func.params):
            raise self.error("@cache is not supported on generators and functions with **kwargs",
                             func.node)
        keys = [p.info.cpp_name for p in func.params]
        if func.kind == "method":
            keys.insert(0, "py::self(this)")
        return join_code(f"return {memo}([&]() -> {self.return_type(func)} {{", lines,
                         f"}}{''.join(', ' + k for k in keys)});").split("\n")

    def memo_type(self, func: FuncInfo) -> str:
        params = [self.types.slot(p.info.var) for p in func.params]
        if func.kind == "method":
            params.insert(0, f"py::Ref<{self.class_ref(func.cls)}>")
        return f"py::functools::Memo<{self.return_type(func)}({', '.join(params)})>"

    def memo_size(self, func: FuncInfo) -> str:
        """The constructor argument of the Memo; nothing for an unlimited cache."""
        size = func.cache_maxsize
        if size is None or isinstance(size, ast.Constant) and size.value is None:
            return ""
        if not isinstance(size, ast.Constant) or not isinstance(size.value, int):
            raise self.error("the size of a cache must be a number", func.node)
        return str(size.value)

    def declare_memo(self, func: FuncInfo) -> str:
        size = self.memo_size(func)
        return f"{self.memo_type(func)} {self.cache_name(func)}{'{' + size + '}' if size else ''};"

    @staticmethod
    def cache_name(func: FuncInfo) -> str:
        return f"{func.cpp_name}_cache"

    def doc(self, node: ast.AST) -> list[str]:
        return docstring_lines(node)

    # -- what `def` does at run time ---------------------------------------
    def define_at_runtime(self, func: FuncInfo, node: ast.FunctionDef) -> None:
        """Default values and decorators are evaluated when `def` runs."""
        self.static_defaults(func)
        if func.decorated_as is not None:
            self.assign_decorated(func, self.func_value(func, node), node)

    def static_defaults(self, func: FuncInfo) -> None:
        for param in func.params:
            if param.static_default and param.default is not None:
                name = self.static_default_name(func, param)
                if func.cls is not None:
                    name = f"{self.class_ref(func.cls)}::{name}"
                self.out.line(f"{name} = {self.value(param.default, param.info.var).code};")

    def assign_decorated(self, func: FuncInfo, start: Ex, node: ast.AST) -> None:
        self.bind_name(func.decorated_as, self.decorate(func, start), node)

    def decorate(self, func: FuncInfo, value: Ex) -> Ex:
        """Apply the decorators, innermost first."""
        for decorator in reversed(func.decorators):
            sym = getattr(decorator, "sym", None)
            if isinstance(sym, FuncInfo) and sym.decorated_as is None:
                arg = self.types.convert(value, sym.params[0].info.var)
                value = self.call_result(f"{self.func_name(sym)}({arg.code})", sym)
                continue
            if isinstance(sym, ClassInfo):
                init = sym.ctor_params()
                arg = self.types.convert(value, init[0].info.var)
                value = Ex(f"py::make<{self.class_ref(sym)}>({arg.code})", _instance(sym))
                continue
            target = self.expr(decorator)
            if isinstance(target.ty, FuncT):
                arg = self.types.convert(value, target.ty.params[0])
                value = Ex(f"{target.paren(16)}({arg.code})", slot(target.ty.ret))
            else:
                boxed = self.types.convert(target, ANY, explicit=True)
                value = Ex(f"{boxed.code}({self.types.convert(value, ANY).code})", ANY)
        return value


def _instance(cls: ClassInfo):
    from ..types import InstT
    return InstT(cls)


__all__ = ["FunctionMixin", "ParamInfo", "wrap_signature"]
