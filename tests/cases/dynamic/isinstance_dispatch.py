from dataclasses import dataclass


@dataclass
class Num:
    value: int


@dataclass
class Add:
    left: object
    right: object


@dataclass
class Mul:
    left: object
    right: object


@dataclass
class Neg:
    inner: object


def evaluate(node: object) -> int:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Add):
        return evaluate(node.left) + evaluate(node.right)
    if isinstance(node, Mul):
        return evaluate(node.left) * evaluate(node.right)
    if isinstance(node, Neg):
        return -evaluate(node.inner)
    raise TypeError(f"unknown node {node!r}")


def show(node: object) -> str:
    match node:
        case Num(value=v):
            return str(v)
        case Add(left=a, right=b):
            return f"({show(a)} + {show(b)})"
        case Mul(left=a, right=b):
            return f"{show(a)}*{show(b)}"
        case Neg(inner=x):
            return "-" + show(x)
        case _:
            return "?"


trees: list[object] = [Num(5), Add(Num(1), Mul(Num(2), Num(3))), Neg(Add(Num(4), Neg(Num(9)))),
                       Mul(Add(Num(1), Num(1)), Add(Num(2), Num(2)))]
for tree in trees:
    print(show(tree), "=", evaluate(tree))
print(trees[1])
try:
    evaluate(Add(Num(1), "two"))
except TypeError as e:
    print(e)
