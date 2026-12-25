"""A B+ tree: sorted keys, values only in the leaves, leaves linked for range scans."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Generic, Iterator, Optional, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class _Node(Generic[K, V]):
    __slots__ = ("keys", "children", "values", "next")

    def __init__(self, leaf: bool):
        self.keys: list[K] = []
        self.children: Optional[list[_Node[K, V]]] = None if leaf else []
        self.values: list[V] = []
        self.next: Optional[_Node[K, V]] = None

    @property
    def is_leaf(self) -> bool:
        return self.children is None


class BPlusTree(Generic[K, V]):
    def __init__(self, order: int = 16):
        if order < 3:
            raise ValueError("order must be at least 3")
        self.order = order
        self._root: _Node[K, V] = _Node(leaf=True)
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def __contains__(self, key: K) -> bool:
        return self.get(key) is not None

    def _leaf_for(self, key: K) -> _Node[K, V]:
        node = self._root
        while node.children is not None:
            node = node.children[bisect_right(node.keys, key)]
        return node

    def get(self, key: K, default: Optional[V] = None) -> Optional[V]:
        leaf = self._leaf_for(key)
        i = bisect_left(leaf.keys, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            return leaf.values[i]
        return default

    def __setitem__(self, key: K, value: V) -> None:
        split = self._insert(self._root, key, value)
        if split is not None:
            middle, right = split
            root: _Node[K, V] = _Node(leaf=False)
            root.keys = [middle]
            root.children = [self._root, right]
            self._root = root

    def _insert(self, node: _Node[K, V], key: K, value: V) -> Optional[tuple[K, _Node[K, V]]]:
        if node.children is None:
            i = bisect_left(node.keys, key)
            if i < len(node.keys) and node.keys[i] == key:
                node.values[i] = value
                return None
            node.keys.insert(i, key)
            node.values.insert(i, value)
            self._size += 1
        else:
            i = bisect_right(node.keys, key)
            split = self._insert(node.children[i], key, value)
            if split is None:
                return None
            node.keys.insert(i, split[0])
            node.children.insert(i + 1, split[1])
        return self._split(node) if len(node.keys) > self.order else None

    def _split(self, node: _Node[K, V]) -> tuple[K, _Node[K, V]]:
        half = len(node.keys) // 2
        right: _Node[K, V] = _Node(leaf=node.is_leaf)
        middle = node.keys[half]
        if node.children is None:
            right.keys, node.keys = node.keys[half:], node.keys[:half]
            right.values, node.values = node.values[half:], node.values[:half]
            right.next, node.next = node.next, right
        else:
            right.keys, node.keys = node.keys[half + 1:], node.keys[:half]
            right.children, node.children = node.children[half + 1:], node.children[:half + 1]
        return middle, right

    def __delitem__(self, key: K) -> None:
        """Remove a key. Leaves may become small or empty, the order stays right."""
        leaf = self._leaf_for(key)
        i = bisect_left(leaf.keys, key)
        if i == len(leaf.keys) or leaf.keys[i] != key:
            raise KeyError(key)
        del leaf.keys[i], leaf.values[i]
        self._size -= 1

    def items(self, low: Optional[K] = None, high: Optional[K] = None, *,
              include_low: bool = True, include_high: bool = True) -> Iterator[tuple[K, V]]:
        """The items from ``low`` to ``high`` in order; None means no limit."""
        if low is None:
            node, start = self._first_leaf(), 0
        else:
            node = self._leaf_for(low)
            start = bisect_left(node.keys, low) if include_low else bisect_right(node.keys, low)
        current: Optional[_Node[K, V]] = node
        while current is not None:
            for i in range(start, len(current.keys)):
                key = current.keys[i]
                if high is not None and (key > high or key == high and not include_high):
                    return
                yield key, current.values[i]
            current, start = current.next, 0

    def _first_leaf(self) -> _Node[K, V]:
        node = self._root
        while node.children:
            node = node.children[0]
        return node

    def __iter__(self) -> Iterator[K]:
        return (key for key, _ in self.items())

    @property
    def height(self) -> int:
        levels, node = 1, self._root
        while node.children:
            levels, node = levels + 1, node.children[0]
        return levels
