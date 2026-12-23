"""Readable listing of what inference found (`py2cpp file.py --types`)."""
from __future__ import annotations

from ..model import ClassInfo, FuncInfo, Program
from ..types import show


def signature(func: FuncInfo) -> str:
    parts = [func.self_name] if func.self_name else []
    starred = False
    for p in func.params:
        prefix = {"vararg": "*", "kwarg": "**"}.get(p.kind, "")
        starred |= p.kind == "vararg"
        if p.kind == "kwonly" and not starred:
            parts.append("*")
            starred = True
        parts.append(f"{prefix}{p.name}: {show(p.info.var)}" + (" = ..." if p.default else ""))
    return f"{func.name}({', '.join(parts)}) -> {show(func.ret)}"


def _function(func: FuncInfo, indent: str, program: Program, out: list[str]) -> None:
    flags = [n for n in ("pure", "escapes", "is_recursive", "is_overridden", "cache",
                         "is_contextmanager") if getattr(func, n)]
    kind = f"{func.kind} " if func.kind in ("staticmethod", "classmethod", "property", "setter",
                                            "lambda") else ""
    out.append(f"{indent}{kind}def {signature(func)}" + (f"  [{', '.join(flags)}]" if flags else ""))
    params = {p.name for p in func.params}
    for name, info in func.locals.items():
        if name not in params:
            out.append(f"{indent}    {name}: {show(info.var)}" + ("  [cell]" if info.needs_cell else ""))
        elif info.needs_cell:
            out.append(f"{indent}    {name}  [cell]")
    for other in program.functions:
        if other.parent is func:
            _function(other, indent + "    ", program, out)


def _class(cls: ClassInfo, indent: str, program: Program, out: list[str]) -> None:
    bases = f"({', '.join(b.name for b in cls.bases)})" if cls.bases else ""
    out.append(f"{indent}class {cls.qualname}{bases}")
    for name, info in cls.fields.items():
        out.append(f"{indent}    {name}: {show(info.var)}")
    for name, info in cls.class_attrs.items():
        out.append(f"{indent}    {name}: {show(info.var)}  [class]")
    for func in program.functions:
        if func.cls is cls and func.parent is cls.parent_func:
            _function(func, indent + "    ", program, out)


def dump_types(program: Program) -> str:
    """Every function, class and variable with its inferred type."""
    out: list[str] = []
    for module in program.modules:
        out.append(f"module {module.name}")
        for name, info in module.globals.items():
            out.append(f"    {name}: {show(info.var)}")
        for func in program.functions:
            if func.module is module and func.cls is None and func.parent is None:
                _function(func, "    ", program, out)
        for cls in program.classes:
            if cls.module is module:
                _class(cls, "    ", program, out)
    return "\n".join(out) + "\n"
