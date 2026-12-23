PUZZLE = [
    "53..7....",
    "6..195...",
    ".98....6.",
    "8...6...3",
    "4..8.3..1",
    "7...2...6",
    ".6....28.",
    "...419..5",
    "....8..79",
]


def parse(rows):
    return [[0 if ch == "." else int(ch) for ch in row] for row in rows]


def candidates(grid, r, c):
    used = set(grid[r]) | {grid[i][c] for i in range(9)}
    br, bc = 3 * (r // 3), 3 * (c // 3)
    used.update(grid[i][j] for i in range(br, br + 3) for j in range(bc, bc + 3))
    return [v for v in range(1, 10) if v not in used]


def solve(grid, stats):
    best = None
    for r in range(9):
        for c in range(9):
            if grid[r][c] == 0:
                options = candidates(grid, r, c)
                if best is None or len(options) < len(best[2]):
                    best = (r, c, options)
    if best is None:
        return True
    r, c, options = best
    for v in options:
        grid[r][c] = v
        stats["guesses"] += 1
        if solve(grid, stats):
            return True
    grid[r][c] = 0
    return False


def show(grid):
    for i, row in enumerate(grid):
        if i and i % 3 == 0:
            print("------+-------+------")
        print(" | ".join(" ".join(str(v or ".") for v in row[j:j + 3]) for j in (0, 3, 6)))


grid = parse(PUZZLE)
show(grid)
stats = {"guesses": 0}
print(solve(grid, stats), stats["guesses"])
show(grid)
print(all(sorted(row) == list(range(1, 10)) for row in grid))
bad = parse(["11......."] + ["........."] * 8)
bad[0] = [0, 2, 3, 4, 5, 6, 7, 8, 9]
bad[1][0] = 1
print(solve(bad, stats))
