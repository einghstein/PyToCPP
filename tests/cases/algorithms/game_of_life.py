def neighbors(cell):
    x, y = cell
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx or dy:
                yield x + dx, y + dy


def step(alive):
    counts = {}
    for cell in alive:
        for n in neighbors(cell):
            counts[n] = counts.get(n, 0) + 1
    return {c for c, k in counts.items() if k == 3 or (k == 2 and c in alive)}


def render(alive, width, height):
    return "\n".join(
        "".join("#" if (x, y) in alive else "." for x in range(width))
        for y in range(height)
    )


glider = {(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)}
blinker = {(6, 1), (6, 2), (6, 3)}
world = glider | blinker
for generation in range(9):
    if generation % 2 == 0:
        print("generation", generation, "population", len(world))
        print(render(world, 9, 7))
    world = step(world)
moved = glider
for _ in range(4):
    moved = step(moved)
print(moved == {(x + 1, y + 1) for x, y in glider}, sorted(moved))
print(step(step(blinker)) == blinker, step(set()), step({(0, 0)}))
