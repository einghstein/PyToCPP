from typing import Iterator


def solve(n: int, row: int = 0, cols: set[int] | None = None, d1: set[int] | None = None,
          d2: set[int] | None = None, placed: list[int] | None = None) -> Iterator[list[int]]:
    if cols is None or d1 is None or d2 is None or placed is None:
        cols, d1, d2, placed = set(), set(), set(), []
    if row == n:
        yield placed[:]
        return
    for c in range(n):
        if c in cols or row + c in d1 or row - c in d2:
            continue
        cols.add(c)
        d1.add(row + c)
        d2.add(row - c)
        placed.append(c)
        yield from solve(n, row + 1, cols, d1, d2, placed)
        placed.pop()
        cols.remove(c)
        d1.remove(row + c)
        d2.remove(row - c)


def draw(sol: list[int]) -> str:
    n = len(sol)
    return "\n".join("." * c + "Q" + "." * (n - c - 1) for c in sol)


for n in range(1, 9):
    solutions = list(solve(n))
    print(n, len(solutions), solutions[0] if solutions else None)
print(draw(next(solve(6))))
