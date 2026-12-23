"""Can control reach the end of a block?  Which variables does a block assign?"""
from __future__ import annotations

import ast
from typing import Any, Iterable


def falls_through(body: list[ast.stmt]) -> bool:
    return all(_passes(stmt) for stmt in body)


def _passes(stmt: ast.stmt) -> bool:
    if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
        return False
    if isinstance(stmt, ast.If):
        const = getattr(stmt, "const", None)
        if const is not None:
            return falls_through(stmt.body if const else stmt.orelse)
        return falls_through(stmt.body) or falls_through(stmt.orelse)
    if isinstance(stmt, ast.While):
        if getattr(stmt, "const", None) is True and not _has_break(stmt.body):
            return False
        return True
    if isinstance(stmt, ast.Try):
        if not falls_through(stmt.finalbody):
            return False
        normal = falls_through(stmt.body) and falls_through(stmt.orelse)
        return normal or any(falls_through(h.body) for h in stmt.handlers)
    if isinstance(stmt, ast.With):
        if falls_through(stmt.body):
            return True
        managers = getattr(stmt, "managers", None) or []
        return any(m.kind != "stub" for m in managers)      # __exit__ may swallow an exception
    if isinstance(stmt, ast.Match):
        last = stmt.cases[-1]
        complete = last.guard is None and _irrefutable(last.pattern)
        return not complete or any(falls_through(c.body) for c in stmt.cases)
    return True


def _irrefutable(pattern: ast.pattern) -> bool:
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or _irrefutable(pattern.pattern)
    return isinstance(pattern, ast.MatchOr) and any(map(_irrefutable, pattern.patterns))


def _has_break(body: Iterable[ast.AST]) -> bool:
    for stmt in body:
        if isinstance(stmt, ast.Break):
            return True
        if isinstance(stmt, (ast.For, ast.While)):
            if _has_break(stmt.orelse):
                return True
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.ClassDef, ast.expr)):
            continue
        if _has_break(ast.iter_child_nodes(stmt)):
            return True
    return False


def stored_variables(nodes: Iterable[ast.AST]) -> set[Any]:
    """Every VarInfo some statement of ``nodes`` may rebind."""
    out: set[Any] = set()
    for root in nodes:
        for n in ast.walk(root):
            if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
                out.add(getattr(n, "sym", None))
            elif isinstance(n, (ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
                out.add(getattr(n, "info", None))
    out.discard(None)
    return out


def is_rebound(info: Any) -> bool:
    """May the variable hold different values over time?"""
    return info.assign_count > 1 or any(b.loops for b in getattr(info, "bindings", ()))
