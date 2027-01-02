"""Files: includes, namespaces, declaration order, py_init() and main()."""
from __future__ import annotations

import ast
from typing import Iterable, Optional

from ..model import ClassInfo, FuncInfo, ModuleInfo, VarInfo
from ..types import NONE
from .classes import literal_default
from .comments import docstring_lines, without_docstring
from .context import Generator
from .cpptypes import needs_init, slot
from .emitter import Emitter
from .support import support_code
from .analysis import builds_table
from .writer import Writer


class ModuleWriter:
    """Writes the C++ of one Python module."""

    def __init__(self, gen: Generator, module: ModuleInfo) -> None:
        self.gen = gen
        self.module = module
        self.namespace = module.cpp_namespace
        self.classes = [c for c in gen.program.classes
                        if c.module is module and not self._annotation_only(c)]
        self.functions = sorted(module.functions.values(), key=lambda f: f.node.lineno)
        self.functions = [f for f in dict.fromkeys(self.functions) if f.kind == "function"]

    @staticmethod
    def _annotation_only(cls: ClassInfo) -> bool:
        return cls.is_protocol and not cls.subclasses

    def emitter(self, func: Optional[FuncInfo] = None) -> Emitter:
        return Emitter(self.gen, self.module, func)

    # -- order -------------------------------------------------------------
    def _definitions(self) -> list:
        """Functions and classes in source order."""
        items = [*self.functions, *self.classes]
        return sorted(items, key=lambda i: i.node.lineno)

    def _used_functions(self, node: ast.AST) -> Iterable[FuncInfo]:
        for n in ast.walk(node):
            sym = getattr(n, "sym", None)
            if isinstance(sym, FuncInfo) and sym.kind == "function" and sym.module is self.module:
                yield sym

    def early_functions(self) -> list[FuncInfo]:
        """Functions used before their definition: they need a prototype."""
        defined: set[FuncInfo] = set()
        early: dict[FuncInfo, None] = {}
        for item in self._definitions():
            if isinstance(item, FuncInfo):
                defined.add(item)
            for func in self._used_functions(item.node):
                if func not in defined:
                    early[func] = None
        return sorted(early, key=lambda f: f.node.lineno)

    def early_classes(self) -> list[ClassInfo]:
        """Classes mentioned in the declarations of others before their own."""
        text = ""
        early = []
        for cls in self.classes:
            out = Writer()
            self._class_emitter(cls, quiet=True).class_declaration(cls, out)
            text += "\n".join(out.lines)
            later = self.classes[self.classes.index(cls) + 1:]
            for other in later:
                names = (f"<{other.cpp_name}>", f"::{other.cpp_name}>", f" {other.cpp_name}*",
                         f"<{other.cpp_name}*")
                if other not in early and any(n in text for n in names):
                    early.append(other)
        return [c for c in self.classes if c in early]

    def _class_emitter(self, cls: ClassInfo, quiet: bool = False) -> Emitter:
        emitter = Emitter(self.gen, self.module, None, cls)
        if quiet:                       # a dry run must not use up the comments
            comments = self.gen.comments[self.module]
            saved = dict(comments.own), dict(comments.trailing)
            original = emitter.class_declaration

            def run(target: ClassInfo, out: Writer) -> None:
                original(target, out)
                comments.own, comments.trailing = dict(saved[0]), dict(saved[1])

            emitter.class_declaration = run     # type: ignore[method-assign]
        return emitter

    # -- parts -------------------------------------------------------------
    def comments_above(self, node: ast.stmt, out: Writer) -> None:
        body = self.module.tree.body
        previous = 0
        for stmt in body:
            if stmt.lineno >= node.lineno:
                break
            previous = stmt.end_lineno or previous
        first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
        for text in self.gen.comments[self.module].before(previous + 1, first - 1):
            out.line(text)

    def write_classes(self, out: Writer) -> None:
        early = self.early_classes()
        for cls in early:
            out.line(f"class {cls.cpp_name};")
        for cls in self.classes:
            out.blank()
            self.comments_above(cls.node, out)
            self._class_emitter(cls).class_declaration(cls, out)

    def write_variables(self, out: Writer, inline: bool) -> None:
        """Namespace variables; py_init() gives them their values."""
        emitter = self.emitter()
        mark = "inline " if inline else ""
        out.blank()
        for info in self.module.globals.values():
            if self.gen.is_local_global(info) or getattr(info, "skip", False):
                continue
            ty = emitter.types.variable(info)
            literal = self.constant_value(info)
            if literal is not None:
                value = emitter.types.convert(literal, info.var)
                if info.node is not None:
                    self.comments_above(info.node, out)
                comment = self.gen.comments[self.module].on(info.node.lineno, info.node.lineno) \
                    if info.node is not None else None
                out.line(f"{mark}const {ty} {info.cpp_name} = {value.code};"
                         + (f"  {comment}" if comment else ""))
            else:
                out.line(f"{mark}{ty} {info.cpp_name}{' = 0' if info in self.gen.native else needs_init(slot(info.var))};")
        for func in self.functions:
            for param in func.params:
                if param.static_default:
                    out.line(f"{mark}{emitter.types.slot(param.info.var)} "
                             f"{emitter.static_default_name(func, param)};")
            if func.cache:
                out.line(f"{mark}{emitter.declare_memo(func)}")

    def constant_value(self, info: VarInfo):
        """The literal of a module constant that is assigned exactly once."""
        if info.assign_count != 1 or not hasattr(info, "constant_node"):
            return None
        literal = literal_default(info.constant_node)
        return None if literal is None or literal.ty is NONE else literal

    def write_definitions(self, out: Writer, prototypes_elsewhere: bool) -> None:
        early = [] if prototypes_elsewhere else self.early_functions()
        if early:
            out.blank()
            for func in early:
                out.line(self.emitter(func).prototype(func))
        for item in self._definitions():
            out.blank()
            if isinstance(item, FuncInfo):
                self.comments_above(item.node, out)
                for text in docstring_lines(item.node):
                    out.line(text)
                declared = prototypes_elsewhere or item in early
                self.emitter(item).definition(item, out, defaults=not declared)
            else:
                self._class_emitter(item).class_definitions(item, out)

    def write_init(self, out: Writer) -> None:
        emitter = self.emitter()
        body = without_docstring(self.module.tree.body)
        body = [s for s in body if not self._is_constant_assignment(s)]
        emitter.analyse(body, None)
        with emitter.capture() as buffer:
            emitter.block(body, None)
        lines = buffer.lines
        while lines and not lines[-1]:
            lines.pop()
        while lines and not lines[0]:
            lines.pop(0)
        out.blank()
        table = not self.module.is_main and builds_table(body)
        with out.block(f"{'PYRT_TABLE ' if table else ''}void py_init()"):
            if not self.module.is_main:
                out.line("static bool done = false;")
                out.line("if (std::exchange(done, true)) return;")
            out.extend(lines)

    @staticmethod
    def _is_constant_assignment(stmt: ast.stmt) -> bool:
        return getattr(stmt, "constant_global", False)

    def mark_constants(self) -> None:
        """Find `NAME = literal` statements that become C++ constants."""
        for stmt in self.module.tree.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                target = stmt.targets[0]
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                target = stmt.target
            else:
                continue
            info = getattr(target, "sym", None)
            if isinstance(target, ast.Name) and isinstance(info, VarInfo) \
                    and info.assign_count == 1 and info not in self.gen.effects.mutable \
                    and not self.gen.is_local_global(info) \
                    and slot(info.var) is getattr(stmt.value, "ty", None):
                info.constant_node = stmt.value             # type: ignore[attr-defined]
                if self.constant_value(info) is not None:
                    info.node = stmt
                    stmt.constant_global = True             # type: ignore[attr-defined]


def includes(gen: Generator) -> list[str]:
    """Runtime headers the program needs, with the macros that configure them."""
    lines = []
    if gen.options.bigint:
        lines.append("#define PYRT_BIGINT")
    if gen.options.fast_float:
        lines.append("#define PYRT_FAST_FLOAT")
    if gen.program.uses_threads:
        lines.append("#define PYRT_THREADS")
    if "mod_pygame.hpp" in gen.headers:
        lines.append("#define PYRT_SDL")                      # build.py: link with SDL2
    # io.UnsupportedOperation is an OSError and a ValueError.
    files = gen.opens_files and "ValueError" in gen.caught
    # numpy's AxisError is a ValueError and an IndexError.
    files = files or "mod_numpy.hpp" in gen.headers and bool({"IndexError", "LookupError"} & set(gen.caught))
    if files or "mod_decimal.hpp" in gen.headers or any(c.several_bases and c.stub_bases() for c in gen.program.classes):
        lines.append("#define PYRT_SHARED_BASES")
    lines.append('#include "pyrt/pyrt.hpp"')
    lines += [f'#include "pyrt/{h}"' for h in gen.headers]
    return lines


def file_stem(module: ModuleInfo) -> str:
    return getattr(module, "stem", None) or module.name.replace(".", "_")


def name_files(modules: list[ModuleInfo], main: ModuleInfo) -> None:
    """html.parser next to a program called html_parser.py: each module needs files of its own."""
    taken = {main.name.lower(), f"{main.name.lower()}_fwd"}   # the program keeps its name
    for module in sorted((m for m in modules if m is not main), key=lambda m: ("." in m.name, m.name)):
        stem = module.name.replace(".", "_")
        while stem.lower() in taken:
            stem += "_"
        taken.add(stem.lower())
        module.stem = stem                                    # type: ignore[attr-defined]


def _banner(module: ModuleInfo, out: Writer) -> None:
    out.line(f"// Generated by PyToCPP from {module.path.rsplit('/', 1)[-1]}")


def _support(gen: Generator, out: Writer) -> None:
    lines = support_code(gen.support)
    if lines:
        if "intern" in gen.support:
            out.line("#include <set>")
        out.blank()
        out.extend(lines)


def _main_function(gen: Generator, out: Writer) -> None:
    out.blank()
    out.line("int main(int argc, char** argv) {")
    out.line(f"    return py::run_main(argc, argv, {gen.program.main.cpp_namespace}::py_init);")
    out.line("}")


def _head_comments(gen: Generator, module: ModuleInfo, out: Writer) -> None:
    """Comments and the docstring at the top of the file."""
    body = module.tree.body
    if not body:
        return
    documented = ast.get_docstring(module.tree) is not None
    if documented or isinstance(body[0], (ast.Import, ast.ImportFrom)):
        for text in gen.comments[module].before(1, body[0].lineno - 1):
            out.line(text)
    if documented:
        for text in docstring_lines(module.tree):
            out.line(text)


def write_single(gen: Generator) -> dict[str, str]:
    module = gen.program.main
    writer = ModuleWriter(gen, module)
    writer.mark_constants()
    head = Writer()
    _head_comments(gen, module, head)
    body = Writer()
    writer.write_classes(body)
    writer.write_variables(body, inline=False)
    writer.write_definitions(body, prototypes_elsewhere=False)
    writer.write_init(body)
    out = Writer()
    _banner(module, out)
    out.extend(head.lines)
    for line in includes(gen):
        out.line(line)
    _support(gen, out)
    out.blank()
    out.line(f"namespace {module.cpp_namespace} {{")
    out.line()
    out.extend(body.lines)
    out.blank()
    out.line(f"}}  // namespace {module.cpp_namespace}")
    _main_function(gen, out)
    return {f"{file_stem(module)}.cpp": tidy(out.lines)}


def write_several(gen: Generator) -> dict[str, str]:
    """One header and one source file per module, plus forward declarations."""
    program = gen.program
    writers = {m: ModuleWriter(gen, m) for m in program.modules}
    for writer in writers.values():
        writer.mark_constants()
    name_files(program.modules, program.main)
    main = file_stem(program.main)
    files: dict[str, str] = {}
    fwd = Writer()
    fwd.line("// Generated by PyToCPP: forward declarations of every class")
    fwd.line("#pragma once")
    for line in includes(gen):
        fwd.line(line)
    for module, writer in writers.items():
        fwd.blank()
        fwd.line(f"namespace {module.cpp_namespace} {{")
        for cls in writer.classes:
            fwd.line(f"class {cls.cpp_name};")
        fwd.line("void py_init();")
        fwd.line("}")
    for module, writer in writers.items():
        stem = file_stem(module)
        header = Writer()
        _banner(module, header)
        header.line("#pragma once")
        header.line(f'#include "{main}_fwd.hpp"')
        bases = {b.module for c in writer.classes for b in c.bases if not b.is_stub} - {module}
        for other in sorted(bases, key=lambda m: m.name):
            header.line(f'#include "{file_stem(other)}.hpp"')
        head = Writer()
        _head_comments(gen, module, head)
        header.blank()
        header.line(f"namespace {module.cpp_namespace} {{")
        header.line()
        writer.write_classes(header)
        writer.write_variables(header, inline=True)
        header.blank()
        for func in writer.functions:
            header.line(writer.emitter(func).prototype(func))
        header.blank()
        header.line(f"}}  // namespace {module.cpp_namespace}")
        files[f"{stem}.hpp"] = tidy(header.lines)
        source = Writer()
        _banner(module, source)
        source.extend(head.lines)
        for other in [module, *(m for m in program.modules if m is not module)]:
            source.line(f'#include "{file_stem(other)}.hpp"')
        source.blank()
        source.line(f"namespace {module.cpp_namespace} {{")
        source.line()
        writer.write_definitions(source, prototypes_elsewhere=True)
        writer.write_init(source)
        source.blank()
        source.line(f"}}  // namespace {module.cpp_namespace}")
        if module.is_main:
            _main_function(gen, source)
        files[f"{stem}.cpp"] = tidy(source.lines)
    _support(gen, fwd)
    files[f"{main}_fwd.hpp"] = tidy(fwd.lines)
    return files


def tidy(lines: list[str]) -> str:
    """No trailing spaces, no double blank lines, one newline at the end."""
    out: list[str] = []
    for line in lines:
        line = line.rstrip()
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"
