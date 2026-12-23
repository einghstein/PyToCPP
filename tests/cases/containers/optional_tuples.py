from dataclasses import dataclass
from typing import Optional


def find(grid, what):
    for y, row in enumerate(grid):
        for x, cell in enumerate(row):
            if cell == what:
                return x, y
    return None


def path(start, goal):
    came = {start: None}
    todo = [start]
    while todo:
        x, y = here = todo.pop(0)
        if here == goal:
            break
        for step in ((x + 1, y), (x, y + 1)):
            if step not in came and max(step) < 5:
                came[step] = here
                todo.append(step)
    out = []
    while here is not None:
        out.append(here)
        here = came[here]
    return out[::-1]


@dataclass
class Mob:
    name: str
    pos: Optional[tuple] = None
    last: Optional[tuple[int, int]] = None

    def move(self, dx, dy):
        self.last = self.pos
        if self.pos is None:
            self.pos = (0, 0)
        self.pos = self.pos[0] + dx, self.pos[1] + dy


grid = ["..#", ".@.", "$.."]
for c in "@$x":
    where = find(grid, c)
    print(where, where is None, bool(where), type(where).__name__, repr(where))
    if where:
        a, b = where
        print(a + b, where[0] * 2, where == (1, 1), where in {(1, 1), (5, 5)}, len(where), where + (7,), f"{where}")
print(path((0, 0), (2, 3)))
m = Mob("m")
m.move(1, 2)
print(m, m.last)
m.move(1, 2)
print(m, m.last == (1, 2), m == Mob("m", (2, 4), (1, 2)), hash(m.pos) == hash((2, 4)))
best = None
for p in [(3, 1), (1, 9), (2, 2)]:
    if best is None or p < best:
        best = p
print(best, sorted([(3, 1), best]), min(best), sum(best), [q * 2 for q in best])
spots = {(0, 0): "a", (1, 1): "b"}
print(spots.get(find(grid, "@")), spots.get(find(grid, "x"), "none"), find(grid, "x") in spots)
try:
    x, y = find(grid, "x")
except TypeError as e:
    print(e)
try:
    print(find(grid, "x")[0])
except TypeError as e:
    print(e)
mixed = None
for i in range(2):
    mixed = (i, "text") if i else None
print(mixed, mixed[1].upper())


def two(x):
    try:
        a, b = x
        return a, b
    except (TypeError, ValueError) as e:
        return f"{type(e).__name__}: {e}"


for x in (None, 5, 2.5, True, (1,), (1, 2, 3), (1, 2), [1], [1, "x"], "a", "ab", {1: 2, 3: 4, 5: 6}, {7, 7.5}, range(2), range(9)):
    print(two(x))
print(two(i for i in range(2)), two(iter([1])), two(map(str, [1, 2, 3])))
flags = [True, False]
p, q = flags
(a, b), c = "xy", 3
[d, e] = {"k": 1, "l": 2}
print(p, q, a, b, c, d, e, two([[1], [2]]))
for i, (x, y) in enumerate([(1, 2), (3, 4)]):
    x, y = y, x
    print(i, x, y, end=" ")
print()


class Bag:
    def __init__(self):
        self.items = [1, 2]

    def __iter__(self):
        return iter([x * 10 for x in self.items])


a, b = Bag()
print(a, b, two(Bag()))
