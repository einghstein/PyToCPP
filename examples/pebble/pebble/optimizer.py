"""Computes what does not depend on anything while the program is compiled."""
from __future__ import annotations

import operator
from typing import Any, Callable

from . import nodes as n

_FOLDED: dict[str, Callable[[Any, Any], Any]] = {
    "+": operator.add, "-": operator.sub, "*": operator.mul,
    "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
_LIMIT = 2**53


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def fold(node: n.Expr) -> n.Expr:
    """``node`` or something simpler that has the same value."""
    if isinstance(node, (n.Binary, n.Logical)):
        node.left, node.right = fold(node.left), fold(node.right)
    elif isinstance(node, n.Unary):
        node.operand = fold(node.operand)
    match node:
        case n.Unary(op="-", operand=n.Literal(value=int() | float() as value)) if not isinstance(value, bool):
            return n.Literal(node.span, -value)
        case n.Unary(op="not", operand=n.Literal(value=bool() as value)):
            return n.Literal(node.span, not value)
        case n.Binary(op="+", left=n.Literal(value=str() as left), right=n.Literal(value=str() as right)):
            return n.Literal(node.span, left + right)
        case n.Binary(op=op, left=n.Literal(value=left), right=n.Literal(value=right)) if op in _FOLDED:
            if _is_number(left) and _is_number(right) and abs(left) < _LIMIT and abs(right) < _LIMIT:
                value = _FOLDED[op](left, right)
                if isinstance(value, bool) or abs(value) < _LIMIT:
                    return n.Literal(node.span, value)
        case n.Choice(test=n.Literal(value=bool() as test), yes=yes, no=no):
            return yes if test else no
        case n.Logical(op=op, left=n.Literal(value=bool() as left), right=right):
            return right if left == (op == "and") else node.left
        case n.Template(parts=parts) if all(isinstance(p, n.Literal) and isinstance(p.value, str) for p in parts):
            return n.Literal(node.span, "".join(p.value for p in parts if isinstance(p, n.Literal)))
    return node
