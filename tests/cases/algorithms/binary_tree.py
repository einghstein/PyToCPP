from __future__ import annotations

from typing import Iterator, Optional


class Node:
    def __init__(self, key: int) -> None:
        self.key = key
        self.left: Optional[Node] = None
        self.right: Optional[Node] = None


def insert(root: Optional[Node], key: int) -> Node:
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root


def delete(root: Optional[Node], key: int) -> Optional[Node]:
    if root is None:
        return None
    if key < root.key:
        root.left = delete(root.left, key)
    elif key > root.key:
        root.right = delete(root.right, key)
    else:
        if root.left is None:
            return root.right
        if root.right is None:
            return root.left
        succ = root.right
        while succ.left is not None:
            succ = succ.left
        root.key = succ.key
        root.right = delete(root.right, succ.key)
    return root


def inorder(node: Optional[Node]) -> Iterator[int]:
    if node:
        yield from inorder(node.left)
        yield node.key
        yield from inorder(node.right)


def height(node: Optional[Node]) -> int:
    return 0 if node is None else 1 + max(height(node.left), height(node.right))


def levels(root: Node) -> list[list[int]]:
    out: list[list[int]] = []
    frontier: list[Node] = [root]
    while frontier:
        out.append([n.key for n in frontier])
        frontier = [c for n in frontier for c in (n.left, n.right) if c is not None]
    return out


root: Optional[Node] = None
for k in [50, 30, 70, 20, 40, 60, 80, 35, 45, 30]:
    root = insert(root, k)
assert root is not None
print(list(inorder(root)), height(root))
print(levels(root))
for k in [20, 30, 50, 99]:
    root = delete(root, k)
    assert root is not None
    print("delete", k, list(inorder(root)), levels(root))
