# flags: --trust-annotations
"""Annotations as promises: a value of unknown type is checked where it is stored."""
from dataclasses import dataclass, field, fields
from typing import Any, Optional


@dataclass
class Leaf:
    name: str
    marks: list[int] = field(default_factory=list)


class Sharp(Leaf):
    pass


@dataclass
class Tree:
    leaf: Leaf
    others: list[Leaf]
    seen: dict[str, int]
    best: Optional[Leaf] = None
    size: int = 0
    share: float = 0.0


def look(leaf: Leaf, rest: list[Any]) -> str:
    rest.append(leaf.name)
    return f"{type(leaf).__name__} {leaf.name} {leaf.marks} {len(rest)}"


def numbers(size: int, share: float, flag: bool) -> str:
    return f"{size} {share} {flag}"


things: list[Any] = [Leaf("oak", [1, 2]), Sharp("fir"), [Leaf("ash")], {"a": 1}, None, 3, True, "text", (1, 2)]
rest: list[Any] = []
print(look(things[0], rest), look(things[1], rest), rest)
tree = Tree(things[0], things[2], things[3], things[4])
tree.others.append(things[1])
tree.seen["b"] = things[5]
print(things[2], things[3], tree.best, tree.leaf is things[0], tree.others is things[2])
print(numbers(things[6], things[5], things[6]), Tree(things[0], [], {}, None, things[6], things[5]))
tree.leaf = things[1]
tree.best = tree.leaf if tree.leaf.name == "fir" else None
print(tree.best.name if tree.best else "none", type(tree.best).__name__)
for part in fields(tree):
    value = getattr(tree, part.name)
    print(part.name, type(value).__name__, value)
print({f.name: getattr(thing, f.name) for thing in things[:2] for f in fields(thing)})


def kind(thing: Any, other: "Leaf | Tree") -> str:
    return f"{type(thing).__name__} {type(other).__name__}"


print(kind(Leaf("elm"), Leaf("yew")), [kind(thing, tree) for thing in things], kind(things[0], things[1]))
nothing: Any = things[4]
try:
    print(look(nothing, rest))
except AttributeError as error:
    print("no leaf:", type(error).__name__)
