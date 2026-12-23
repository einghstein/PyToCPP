"""Invariants every inferred program satisfies (used by the tests)."""
from __future__ import annotations

import ast
from typing import Iterator

from ..loader import child_statements
from ..model import CallInfo, Program, VarInfo
from ..types import ANY, BOTTOM, Con, Type, Var, children, show


def check_program(program: Program) -> list[str]:
    """Descriptions of violated invariants; empty when all is well."""
    problems: list[str] = []
    slots: list[tuple[str, Var]] = []
    for m in program.modules:
        for node in _runtime_nodes(m.tree):
            where = f"{m.name}:{getattr(node, 'lineno', '?')}"
            if isinstance(node, ast.expr):
                ty = getattr(node, "ty", None)
                if not isinstance(ty, Type):
                    problems.append(f"{where}: no .ty on {type(node).__name__} {_text(node)}")
                else:
                    slots.append((f"{where} {_text(node)}", Var(ty)))
            if isinstance(node, ast.Call) and not isinstance(getattr(node, "call", None), CallInfo):
                problems.append(f"{where}: no .call on {_text(node)}")
            if isinstance(node, ast.Name) and not hasattr(node, "sym"):
                problems.append(f"{where}: no .sym on {node.id}")
            info = getattr(node, "info", None)
            if isinstance(info, VarInfo):
                slots.append((f"{where} {info.name}", info.var))
        slots += [(f"{m.name}.{n}", i.var) for n, i in m.globals.items()]
    for f in program.functions:
        slots += [(f"{f.qualname}.{n}", i.var) for n, i in f.locals.items()]
        slots.append((f"{f.qualname} result", f.ret))
    for c in program.classes:
        slots += [(f"{c.qualname}.{n}", i.var) for n, i in [*c.fields.items(), *c.class_attrs.items()]]
    for name, var in slots:
        problem = _bad(var, (), False)
        if problem:
            problems.append(f"{name}: {problem}: {show(var)}")
    return problems


def _runtime_nodes(tree: ast.AST) -> Iterator[ast.AST]:
    """Nodes codegen may visit: no annotations, no dead branches, no type-only code."""
    todo: list[ast.AST] = [tree]
    while todo:
        node = todo.pop()
        if getattr(node, "skip", False):
            continue
        yield node
        if isinstance(node, ast.If) and getattr(node, "const", None) is not None:
            todo.extend(node.body if node.const else node.orelse)   # type: ignore[attr-defined]
            continue
        param = getattr(node, "field_param", None)
        if param is not None:                                 # name: T = field(...)
            todo.extend([node.target] + ([param.default] if param.default else []))   # type: ignore
            continue
        for child in child_statements(node):
            if isinstance(child, ast.arg):
                continue
            if isinstance(node, ast.AnnAssign) and child is node.annotation:
                continue
            if isinstance(node, ast.FunctionDef) and (child is node.returns
                                                      or child in node.decorator_list
                                                      or isinstance(child, ast.type_param)):
                continue
            if isinstance(node, ast.ClassDef) and isinstance(child, (ast.expr, ast.keyword)):
                continue
            todo.append(child)


def _text(node: ast.AST) -> str:
    try:
        return ast.unparse(node)[:60]
    except Exception:
        return type(node).__name__


def _bad(var: Var, stack: tuple, boxed: bool) -> str:
    root = var.find()
    if root in stack:
        return "infinite type"
    t = root.type
    if t is BOTTOM:
        return "unknown type left"
    if isinstance(t, Con) and len(t.args) != len(t.cls.type_params):
        return "wrong number of type arguments"
    for child in children(t):
        found = _bad(child, stack + (root,), boxed or t is ANY)
        if found:
            return found
    return ""
