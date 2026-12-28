"""Types proved by `case` patterns and by isinstance() with several classes."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional, Union

@dataclass
class Node:
    line: int
@dataclass
class Number(Node):
    value: float
@dataclass
class Unary(Node):
    op: str
    arg: Node
@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node
    notes: list[str] = field(default_factory=list)
@dataclass
class Compare(Node):
    left: Node
    right: Node
    op: str = "<"
    notes: list[str] = field(default_factory=list)
@dataclass(frozen=True)
class Fixed:
    left: int
    right: int
class Plain:
    def __init__(self, left: str) -> None:
        self.left = left

def swap(node: Node) -> Node:
    if isinstance(node, (Binary, Compare)):
        node.left, node.right = swap(node.right), swap(node.left)
        node.notes.append("swapped")
        node.op += "!"
        node.line += 1
    elif isinstance(node, Unary):
        node.arg = swap(node.arg)
    return node

def show(node: Node) -> str:
    match node:
        case Number(value=v) if node.line > 0:
            return f"{v}@{node.line}"
        case Number():
            return str(node.value)
        case Unary(op="-"):
            return f"-{show(node.arg)}"
        case Binary() | Compare():
            return f"({show(node.left)} {node.op} {show(node.right)}){len(node.notes)}"
        case Unary(op=op) as same:
            return f"{op} {show(same.arg)} {node.arg is same.arg}"
    return "?"

tree = Binary(1, "+", Number(1, 2.0), Unary(2, "-", Compare(3, Number(0, 1.5), Unary(1, "not", Number(2, 4.0)))))
print(show(tree)); print(show(swap(tree))); print(tree)

def which(x: Any) -> str:
    if isinstance(x, (Fixed, Plain)):
        return f"{x.left}"
    if isinstance(x, Binary | Compare):
        return x.op + str(x.line)
    return type(x).__name__
print(which(Fixed(1, 2)), which(Plain("p")), which(tree), which(3))

def store(x: Any) -> str:
    try:
        if isinstance(x, (Fixed, Plain)): x.left = x.left * 2
    except AttributeError as e:
        return f"{type(e).__name__}: {e}"
    return str(x.left)
print(store(Plain("ab")), store(Fixed(1, 2)))

def pair(a: Any, b: Any, k: int) -> Any:
    match a, b:
        case Number(), Number() if a.value == b.value:
            return a.value
        case Number(), Unary(arg=Number() as inner):
            a.value += inner.value
            return a.value, b.op
        case str(), str():
            return a.upper() + b
        case str() | None, _ if k:
            a = Number(1, 5.0)
            return a.value
        case (Binary() | Compare()) as a, b:
            return a.left, b
    return None
print(pair(Number(1, 2.0), Number(2, 2.0), 0), pair(Number(1, 2.0), Unary(1, "-", Number(1, 3.0)), 0), pair("a", "b", 0),
      pair("a", 1, 1), pair(None, 1, 1), pair(None, 1, 0), pair(tree, 7, 0))

def rebound(node: Node) -> list[str]:
    out = []
    while True:
        match node:
            case Unary(arg=arg):
                out.append(node.op)
                node = arg
            case Binary(left=node):
                out.append("left")
                out.append(type(node).__name__)
            case _:
                return out
print(rebound(Unary(1, "a", Unary(1, "b", Binary(1, "+", Unary(1, "c", Number(1, 1.0)), Number(1, 2.0))))))

def ordered(x: Union[Binary, Compare], y: Union[Binary, Compare]) -> tuple[int, int]:
    def bump() -> int:
        y.line = 50
        return 1
    if isinstance(y, (Binary, Compare)):
        return y.line, bump() + y.line
    return 0, 0
print(ordered(tree, Compare(4, tree, tree)))
class Later(Compare):
    pass
print(show(Later(1, Number(0, 1.0), Number(0, 2.0))), which(Later(8, tree, tree)))
