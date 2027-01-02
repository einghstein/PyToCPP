"""Comprehensions, generator expressions, lambdas and nested functions."""
from __future__ import annotations

import ast
from typing import Callable, Iterable, Optional

from ..model import FuncInfo, ParamInfo, VarInfo
from ..types import (ANY, BOOL, FLOAT, INT, NONE, STR, Con, FuncT, TupleT, Type, TypeLike,
                     type_of)
from .base import EmitterBase
from .cpptypes import slot
from .exprs import const_int
from .writer import P_ADD, P_PRIMARY, Ex, join_code

Body = Callable[[], None]


class ClosureMixin(EmitterBase):

    # -- loops -------------------------------------------------------------
    def loop_source(self, node: ast.expr, ints: bool = False) -> Ex:
        """What a loop goes over.  `for (x : f()->items)` would read an object that is gone: C++ keeps
        the result of the whole expression for the loop, but not what it is a part of."""
        if ints:
            args = [self.types.convert(self.expr(a), INT).code for a in node.args]
            return Ex(f"py::ints({', '.join(args)})", self.ty(node))
        ex = self.own(node)
        parts = [node.body, node.orelse] if isinstance(node, ast.IfExp) else [node]
        if ex.raw or all(not isinstance(p, (ast.Attribute, ast.Subscript)) or self._stays(p.value) for p in parts):
            return ex
        return Ex(f"py::keep({ex.code})", ex.ty)

    def _stays(self, node: ast.expr) -> bool:
        """Is it a variable, or a part of one that is not made just now?"""
        if isinstance(node, ast.Attribute):
            return getattr(node, "access", None) in ("field", "classattr", "module", "shared") and self._stays(node.value)
        if isinstance(node, ast.Subscript):
            return not isinstance(node.slice, ast.Slice) and isinstance(self.ty(node.value), (Con, TupleT)) \
                and self._stays(node.value)
        return isinstance(node, ast.Name)

    def loop_header(self, target: ast.expr, iterable: Ex, elem: TypeLike,
                    fresh: Callable[[VarInfo], bool]) -> tuple[str, Optional[Body]]:
        """``for (...)`` plus code that binds the target when the header cannot.

        ``fresh`` tells which variables the loop itself may declare.
        """
        if iterable.raw:
            iterable = self.types.convert(iterable, iterable.ty, explicit=True)
        elem = slot(elem)
        ints = self._native_target(target)
        if isinstance(iterable.ty, TupleT) and elem is not ANY \
                and len({self.types.slot(e) for e in iterable.ty.elems}) > 1:
            # A tuple of different types hands them out as py::Any.
            iterable = Ex(f"py::each<{self.types.cpp(elem)}>({iterable.code})", iterable.ty)
        if isinstance(target, ast.Name) and isinstance(getattr(target, "sym", None), VarInfo):
            info: VarInfo = target.sym
            ty = slot(info.var)
            direct = self.types.same(ty, elem) or ty is ANY
            if direct and fresh(info) and not info.needs_cell and info not in self.vars.flags:
                self.vars.declared.add(info)
                mark = "[[maybe_unused]] " if ty in (BOOL, FLOAT) and info not in self.gen.read \
                    else ""
                return f"for ({mark}{'int' if info in self.gen.native else self.types.cpp(ty)} {info.cpp_name} : {iterable.code})", None
        names = self._binding_names(target, elem, fresh)
        if names is not None:
            unused = not any(i in self.gen.read for i, _ in names)
            mark = "[[maybe_unused]] " if unused else ""
            self.vars.declared.update(i for i, _ in names)
            return f"for ({mark}auto [{', '.join(n for _, n in names)}] : {iterable.code})", None
        item = self.names.fresh("item")
        return (f"for (auto {item} : {iterable.code})",
                lambda: self.assign_to(target, Ex(item, elem, raw=ints, native=ints), fresh))

    def _native_target(self, target: ast.expr) -> bool:
        return isinstance(target, ast.Name) and target.sym in self.gen.native

    def counting_loop(self, node: ast.For) -> Optional[str]:
        """`for i in range(a, b)` as C++ counts, when nothing can tell the difference."""
        if not self._native_target(node.target):
            return None
        info: VarInfo = node.target.sym
        args = node.iter.args
        by = const_int(args[2]) if len(args) == 3 else 1
        stop = args[1] if len(args) > 1 else args[0]
        if not by or not self.is_fresh(info) or info.captured or info.needs_cell or info in self.vars.flags \
                or abs(by) > 2**20 or any(isinstance(n, ast.Call) for n in ast.walk(stop)) or self.is_generator() or self.gen.program.uses_threads and info.kind == "global":
            return None
        names = {getattr(n, "sym", None) for n in ast.walk(stop) if isinstance(n, ast.Name)}
        for part in node.body:
            for n in ast.walk(part):
                if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load) and (n.sym is info or n.sym in names):
                    return None
        with self.capture() as buffer:
            first = self.expr(args[0]) if len(args) > 1 else Ex("0", INT, raw=True)
            last = self.expr(stop)
        if buffer.lines or not (first.raw and last.raw) or any(n is info for n in names) \
                or not self.gen.ranges.may_pass(args, by):
            return None
        self.vars.declared.add(info)
        name = info.cpp_name
        change = f"++{name}" if by == 1 else f"--{name}" if by == -1 else f"{name} {'+' if by > 0 else '-'}= {abs(by)}"
        return f"for (int {name} = {first.code}; {name} {'<' if by > 0 else '>'} {last.paren(P_ADD)}; {change})"

    def _binding_names(self, target: ast.expr, ty: Type, fresh: Callable[[VarInfo], bool]
                       ) -> Optional[list[tuple[VarInfo, str]]]:
        """Names for ``auto [a, b] = ...`` when every element can be declared as it is."""
        if not isinstance(target, (ast.Tuple, ast.List)) or not isinstance(ty, TupleT) \
                or len(target.elts) != len(ty.elems) or not ty.elems:
            return None
        out: list[tuple[VarInfo, str]] = []
        for elt, elem in zip(target.elts, ty.elems):
            info = getattr(elt, "sym", None) if isinstance(elt, ast.Name) else None
            if not isinstance(info, VarInfo) or not fresh(info) or info.needs_cell \
                    or info in self.vars.flags or not self.types.same(slot(info.var), slot(elem)):
                return None
            name = info.cpp_name
            if any(name == n for _, n in out):
                if info in self.gen.read:
                    return None
                name = self.names.fresh(name)
            out.append((info, name))
        return out

    def _comp_loops(self, generators: list[ast.comprehension], body: Body,
                    own: set[VarInfo], first: Optional[Ex] = None) -> None:
        gen, rest = generators[0], generators[1:]
        cells = sorted((i for i in own if i.needs_cell), key=lambda i: i.name)
        for info in cells:                  # lambdas created by the loop share the variable
            self.declare(info)
        own = own - set(cells)
        ints = self._native_target(gen.target)
        if first is not None and ints:
            first = Ex(f"py::ints({first.code})", first.ty)
        iterable = first or self.loop_source(gen.iter, ints)
        header, prologue = self.loop_header(gen.target, iterable, gen.elem_ty, own.__contains__)

        def tests(conditions: list[ast.expr]) -> None:
            if conditions:
                test = self.truth(conditions[0])
                with self.out.block(f"if ({test.code})"):
                    tests(conditions[1:])
            elif rest:
                self._comp_loops(rest, body, own)
            else:
                body()

        with self.out.block(header):
            if prologue is not None:
                prologue()
            tests(gen.ifs)

    def _scoped(self, node: ast.expr, run: Body) -> None:
        """Run with the comprehension's variables visible."""
        names = [i.cpp_name for i in node.scope.values()]
        self.comp_names = self.comp_names + names
        suspends, self.suspends = self.suspends, False
        try:
            run()
        finally:
            self.suspends = suspends
            self.comp_names = self.comp_names[:len(self.comp_names) - len(names)]

    # -- comprehensions ----------------------------------------------------
    def fill(self, node: ast.expr, out: str, ty: Con) -> None:
        """Statements that build the comprehension in the new variable ``out``."""
        self.out.line(f"auto {out} = {self.types.cpp(ty)}::make();")

        def add() -> None:
            if isinstance(node, ast.DictComp):
                key, value = self.operands([
                    (node.key, lambda: self.value(node.key, ty.args[0])),
                    (node.value, lambda: self.value(node.value, ty.args[1]))])
                self.out.line(f"{out}.set({key.code}, {value.code});")
                return
            name = "add" if ty.cls.name in ("set", "frozenset") else "append"
            self.out.line(f"{out}.{name}({self.value(node.elt, ty.args[0]).code});")

        self._scoped(node, lambda: self._comp_loops(
            node.generators, add, set(node.scope.values())))

    def _comprehension(self, node: ast.expr, ty: Type) -> Ex:
        if not isinstance(ty, Con):
            raise self.error(f"internal: comprehension of type {ty!r}", node)
        out = self.names.fresh("result")
        with self.capture() as buffer:
            self.fill(node, out, ty)
        self._no_yield(node)
        return Ex(join_code("[&] {", [*buffer.lines, f"return {out};"], "}()"), ty)

    def _x_ListComp(self, node: ast.ListComp, want: Optional[Type]) -> Ex:
        return self._comprehension(node, self.ty(node))

    _x_SetComp = _x_ListComp
    _x_DictComp = _x_ListComp

    # -- generator expressions ---------------------------------------------
    def eager_generator(self, node: ast.GeneratorExp, ty: Optional[Con] = None) -> Ex:
        """A generator expression whose consumer takes everything at once."""
        if ty is None:
            ty = Con(self._list_class(node), self.ty(node).args)
        return self._comprehension(node, ty)

    def _collect(self, node: ast.GeneratorExp, head: list[str], body: Body, tail: str) -> Ex:
        with self.capture() as buffer:
            for line in head:
                self.out.line(line)
            self._scoped(node, lambda: self._comp_loops(
                node.generators, body, set(node.scope.values())))
            self.out.line(tail)
        self._no_yield(node)
        return Ex(join_code("[&] {", buffer.lines, "}()"), BOOL)

    def quantifier(self, node: ast.GeneratorExp, is_any: bool) -> Ex:
        """any(...) or all(...): stops at the first decisive element."""
        def body() -> None:
            test = self.truth(node.elt)
            test = test if is_any else self.negate(test)
            self.out.line(f"if ({test.code}) return {'true' if is_any else 'false'};")

        return self._collect(node, [], body, f"return {'false' if is_any else 'true'};")

    def integer_sum(self, node: ast.GeneratorExp) -> Ex:
        total = self.names.fresh("total")

        def body() -> None:
            if self.ty(node.elt) is BOOL:
                self.out.line(f"if ({self.truth(node.elt).code}) {total} += 1;")
            else:
                self.out.line(f"{total} += {self.value(node.elt, INT).code};")

        ex = self._collect(node, [f"py::Int {total} = 0;"], body, f"return {total};")
        return ex.with_type(INT)

    def _x_GeneratorExp(self, node: ast.GeneratorExp, want: Optional[Type]) -> Ex:
        """A lazy generator: a coroutine lambda that owns what it uses."""
        first = self.own(node.generators[0].iter)
        first = self.types.convert(first, first.ty, explicit=first.raw)
        source = self.names.fresh("source")
        elem = self.ty(node).args[0]
        own = set(node.scope.values())
        params = [f"{self._source_type(first)} {source}"]
        args = [first.code]
        nodes = [node.elt, *node.generators[0].ifs, *node.generators[1:]]
        child, more_params, more_args = self._detached(nodes, own)
        params += more_params
        args += more_args

        def body() -> None:
            child.suspends = True
            child.out.line(f"co_yield {child.value(node.elt, elem).code};")
            child.suspends = False

        child.comp_names = list(self.comp_names)
        child._scoped(node, lambda: child._comp_loops(
            node.generators, body, own, Ex(source, first.ty)))
        head = f"[]({', '.join(params)}) -> py::GenExp<{self.types.slot(elem)}> {{"
        return Ex(join_code(head, child.out.lines, f"}}({', '.join(args)})"), self.ty(node))

    def _source_type(self, ex: Ex) -> str:
        """Lazy views have unnamed C++ types."""
        if isinstance(ex.ty, Con) and ex.ty.cls.name == "Iterator":
            return "auto"
        return self.types.slot(ex.ty)

    def _detached(self, nodes: Iterable[ast.AST], own: set[VarInfo], shared: bool = False):
        """An emitter for a coroutine lambda, with parameters for all it captures.

        A coroutine outlives the lambda object, so it cannot use lambda captures.
        """
        variables, funcs, uses_self = self.free_names(nodes, own)
        child = self.child(self.func)
        child.vars = self.vars
        params: list[str] = []
        args: list[str] = []
        if uses_self:
            name = self.func_self_name()
            params.append(f"py::Ref<{self.class_ref(self.cls_of_self())}> {name}")
            args.append(self.self_expr if self.self_expr != "this" else "py::self(this)")
            child.self_expr = name
            child.cls = None
        for info in variables:
            ty = self.types.variable(info)
            if info.needs_cell:
                ty = f"py::Cell<{ty}>"
            by_ref = shared and info.assign_count > 1 and not info.needs_cell
            params.append(f"{ty}{'&' if by_ref else ''} {info.cpp_name}")
            args.append(info.cpp_name)
        for func in funcs:
            params.append(f"auto {func.cpp_name}")
            args.append(func.cpp_name)
        return child, params, args

    def func_self_name(self) -> str:
        func = self.func
        while func is not None:
            if func.self_name:
                return func.self_name
            func = func.parent
        return "self"

    def cls_of_self(self):
        func = self.func
        while func is not None:
            if func.cls is not None:
                return func.cls
            func = func.parent
        return self.cls

    def free_names(self, nodes: Iterable[ast.AST], own: set[VarInfo]
                   ) -> tuple[list[VarInfo], list[FuncInfo], bool]:
        """Local variables, nested functions and self used below ``nodes``."""
        variables: dict[VarInfo, None] = {}
        funcs: dict[FuncInfo, None] = {}
        inner_scopes: set[VarInfo] = set(own)
        inner_funcs: set[FuncInfo] = set()
        uses_self = False
        for root in nodes:
            for node in ast.walk(root):
                if getattr(node, "scope", None):
                    inner_scopes.update(node.scope.values())
                info = getattr(node, "info", None)
                if isinstance(info, VarInfo) and info.is_handler:
                    inner_scopes.add(info)
                func = getattr(node, "func", None)
                if isinstance(func, FuncInfo):
                    inner_funcs.add(func)
                if isinstance(node, ast.Name):
                    sym = getattr(node, "sym", None)
                    if getattr(node, "is_self", False) and node.method.kind != "classmethod":
                        uses_self = True
                    elif isinstance(sym, VarInfo) and (sym.kind in ("local", "param")
                                                       or self.gen.is_local_global(sym)):
                        variables[sym] = None
                    elif isinstance(sym, FuncInfo) and sym.kind == "nested":
                        funcs[sym] = None
        kept = [v for v in variables if v not in inner_scopes and v.owner not in inner_funcs]
        return kept, [f for f in funcs if f not in inner_funcs and f is not self.func], uses_self

    # -- lambdas -----------------------------------------------------------
    def child(self, func: Optional[FuncInfo]):
        """An emitter for code nested in this function."""
        new = type(self)(self.gen, self.module, func, self.cls, self.names, self.self_expr)
        new.forward = set(self.forward)
        new.comp_names = list(self.comp_names)
        return new

    def capture_list(self, func: FuncInfo, child) -> str:
        """The lambda introducer; tells ``child`` how to reach self."""
        nodes = [func.node.body] if isinstance(func.node, ast.Lambda) else func.node.body
        own = set(func.locals.values())
        variables, funcs, uses_self = self.free_names(nodes, own)
        funcs = [f for f in funcs if f is not func]
        if not variables and not funcs and not uses_self:
            return "[]"
        if not func.escapes:
            return "[&]"
        parts = []
        if uses_self:
            name = self.func_self_name()
            parts.append(name if self.self_expr != "this" else f"{name} = py::self(this)")
            child.self_expr = name
            child.cls = None
        parts += [v.cpp_name for v in variables]
        parts += [f.cpp_name for f in funcs]
        return f"[{', '.join(parts)}]"

    def _x_Lambda(self, node: ast.Lambda, want: Optional[Type]) -> Ex:
        func: FuncInfo = node.func
        child = self.child(func)
        captures = self.capture_list(func, child)
        params, prologue = child.param_list(func, defaults=False)
        ret = type_of(func.ret)
        with child.capture() as buffer:
            child.out.extend(prologue)
            ex = child.expr(node.body, None if ret is NONE else ret)
            arrow = ""
            if ret is not NONE:
                if ex.raw or ex.void or not self.types.same(ex.ty, ret) \
                        or isinstance(ret, FuncT):
                    arrow = f" -> {self.types.slot(ret)}"
                ex = child.types.convert(ex, ret)
        last = f"{ex.code};" if ret is NONE else f"return {ex.code};"
        head = f"{captures}({', '.join(params)}){arrow} {{"
        if not buffer.lines and "\n" not in last and len(head + last) < 90:
            return self.callable(func, f"{head} {last} }}")
        lines = [*buffer.lines, *last.split("\n")]
        return self.callable(func, join_code(head, lines, "}"))

    # -- parameters --------------------------------------------------------
    def param_list(self, func: FuncInfo, defaults: bool = True) -> tuple[list[str], list[str]]:
        """Parameter declarations of a definition, and lines that move cells in place."""
        params: list[str] = []
        prologue: list[str] = []
        with_default = self.default_suffix(func) if defaults else set()
        for param in func.params:
            info = param.info
            ty = self.types.variable(info)
            name = info.cpp_name
            mark = "" if self.is_used(info) else "[[maybe_unused]] "
            if info.needs_cell:
                name = self.names.fresh(f"{info.cpp_name}_arg")
                prologue.append(f"py::Cell<{ty}> {info.cpp_name}({name});")
                mark = ""
            tail = f" = {self.default_text(func, param)}" if param in with_default else ""
            params.append(f"{mark}{ty} {name}{tail}")
        return params, prologue

    def is_used(self, info: VarInfo) -> bool:
        return info in self.gen.read or info.assign_count > 1

    @staticmethod
    def default_suffix(func: FuncInfo) -> set[ParamInfo]:
        """The last parameters, as far as each has a default C++ can declare."""
        out: set[ParamInfo] = set()
        for param in reversed(func.params):
            if param.kind in ("pos", "kwonly") and param.default is None:
                break
            out.add(param)
        return out

    def default_text(self, func: FuncInfo, param: ParamInfo) -> str:
        if param.kind in ("vararg", "kwarg"):
            return f"{self.types.slot(param.info.var)}::make()"
        with self.capture() as buffer:
            ex = self.default_value(func, param)
        if buffer.lines:
            raise self.error(f"the default of '{param.name}' is too complex", param.default)
        return ex.code

    # -- nested functions --------------------------------------------------
    def nested_def(self, node: ast.FunctionDef) -> None:
        """``def`` inside a function: a lambda in a local variable."""
        func: FuncInfo = node.func
        for param in func.params:
            if param.static_default and param.default is not None:
                name = self.static_default_name(func, param)
                value = self.value(param.default, param.info.var, explicit=True)
                self.out.line(f"auto {name} = {value.code};")
        self._predeclare(func)
        if func.cache:
            self.out.line(f"auto {self.cache_name(func)} = std::make_shared<{self.memo_type(func)}>"
                          f"({self.memo_size(func)});")
        code = self.nested_code(func)
        name = func.cpp_name
        if func.decorated_as is not None:
            value = self.decorate(func, self.callable(func, code))
            self.bind_name(func.decorated_as, value, node)
        elif func in self.forward:
            self.out.line(f"{name} = {code};")
        else:
            self.out.line(f"auto {name} = {code};")

    def _predeclare(self, func: FuncInfo) -> None:
        """Mutually recursive functions: declare the later ones as py::Func first."""
        order = [n.func for n in ast.walk(self._own_node()) if isinstance(n, ast.FunctionDef)
                 and isinstance(getattr(n, "func", None), FuncInfo)]
        for other in func.captured_funcs:
            if other.parent is func.parent and other not in self.forward and other in order \
                    and func in order and order.index(other) > order.index(func):
                if func.escapes:
                    raise self.error("mutually recursive nested functions that outlive their "
                                     "function are not supported", func.node)
                self.forward.add(other)
                self.out.line(f"{self.types.cpp(self._func_type(other))} {other.cpp_name};")

    def _own_node(self) -> ast.AST:
        return self.func.node if self.func is not None else self.module.tree

    def nested_code(self, func: FuncInfo) -> str:
        child = self.child(func)
        recursive = func.is_recursive and func not in self.forward
        captures = self.capture_list(func, child)
        params, prologue = child.param_list(func, defaults=not self._needs_all_args(func))
        if recursive:
            params.insert(0, f"auto& {func.cpp_name}")
            if captures == "[]" and func.is_generator:
                captures = "[&]" if not func.escapes else "[]"
        ret = self.return_type(func)
        if func.is_generator:
            lines = self._nested_generator(func, child)
        else:
            lines = [*prologue, *child.function_body(func)]
            if func.cache:
                memo = self.cache_name(func)
                lines = self.cached_body(func, f"(*{memo})", lines)
                if not captures.startswith("[&"):
                    captures = f"[{memo}]" if captures == "[]" else f"{captures[:-1]}, {memo}]"
        arrow = "" if ret == "void" and not recursive else f" -> {ret}"
        code = join_code(f"{captures}({', '.join(params)}){arrow} {{", lines, "}")
        if self.needs_identity(func):
            code = f"py::identified({code})"
        return f"py::recursive({code})" if recursive else code

    def needs_identity(self, func: FuncInfo) -> bool:
        """Can the program see that two values are the same nested function?  Not if there is only one."""
        if func.kind != "nested" or func.decorated_as is not None or func in self.forward:
            return False
        known = getattr(func, "several", None)
        if known is None:
            known = func.several = self._mentioned_twice(func)    # type: ignore[attr-defined]
        return known

    def _mentioned_twice(self, func: FuncInfo) -> bool:
        around = func.parent.node if func.parent is not None else func.module.tree
        called = {id(n.func) for n in ast.walk(around) if isinstance(n, ast.Call)}
        mentions = [n for n in ast.walk(around) if isinstance(n, ast.Name)
                    and getattr(n, "sym", None) is func and id(n) not in called]
        if not mentions:
            return False
        repeats = [n for n in ast.walk(around) if n is not around and isinstance(
            n, (ast.For, ast.While, ast.FunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
                ast.GeneratorExp))]
        return len(mentions) > 1 or any(
            any(m is mentions[0] for m in ast.walk(r)) and not any(m is func.node for m in ast.walk(r) if m is not r)
            for r in repeats)

    def _nested_generator(self, func: FuncInfo, outer) -> list[str]:
        """The body of a nested generator: a coroutine that owns its captures."""
        outer.func = func
        child, params, args = outer._detached(func.node.body, set(func.locals.values()))
        child.func = func
        own, prologue = child.param_list(func, defaults=False)
        names = [p.split()[-1] for p in own]
        if func.is_recursive:
            params.append(f"auto {func.cpp_name}")
            args.append(func.cpp_name)
        lines = [*prologue, *child.function_body(func)]
        head = f"return []({', '.join([*params, *own])}) -> {self.return_type(func)} {{"
        return join_code(head, lines, f"}}({', '.join([*args, *names])});").split("\n")

    def _needs_all_args(self, func: FuncInfo) -> bool:
        """Must calls spell out the defaults of this nested function?"""
        return func.kind == "nested" and (
            func in self.forward or any(p.static_default for p in func.params))

    def return_type(self, func: FuncInfo) -> str:
        if func.is_generator:
            return f"py::Iter<{self.types.slot(func.yield_var)}>"
        return "int" if func in self.gen.ranges.results else self.types.ret(func.ret)

    def _as_result(self, func: FuncInfo, ex: Ex) -> Ex:
        """What a function returns, as an int if it is one."""
        if func not in self.gen.ranges.results:
            return ex
        return Ex(ex.code if ex.raw else f"py::as_int({ex.code})", INT, ex.prec if ex.raw else P_PRIMARY, raw=True, native=True)


__all__ = ["ClosureMixin", "STR"]
