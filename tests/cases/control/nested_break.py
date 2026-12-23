def search(grid: list[list[int]], target: int) -> tuple[int, int] | None:
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value == target:
                return r, c
    return None


grid: list[list[int]] = [[(r * 7 + c * 3) % 17 for c in range(5)] for r in range(4)]
for row in grid:
    print(row)
for target in [0, 3, 16, 99]:
    print(target, "->", search(grid, target))

found: bool = False
steps: int = 0
for i in range(10):
    for j in range(10):
        steps += 1
        if j > i:
            break
        if i * j == 12:
            found = True
            break
    if found:
        break
print(found, i, j, steps)

pairs: list[tuple[int, int]] = []
n: int = 0
while n < 6:
    n += 1
    m = 0
    while m < n:
        m += 1
        if (n + m) % 2:
            continue
        if m > 4:
            break
        pairs.append((n, m))
    if n == 3:
        continue
    print("row", n, "pairs so far", len(pairs))
print(pairs)
