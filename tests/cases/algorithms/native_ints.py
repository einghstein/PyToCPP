"""Variables that are plain C++ ints, and those that must not be: every result has to be Python's."""
LIMIT = 1000
STEP = 2 ** 31 - 1
table = [x * x % 7 for x in range(10)]


def counters(n: int) -> None:
    small = 0
    for i in range(LIMIT):
        if i % 7 == 3:
            small += 1
        elif i % 5 == 0:
            small -= 2
    free = 0
    for i in range(n):
        free += 1
    print(small, free, i)


def grow() -> None:
    a, b = 0, 1
    for _ in range(80):
        a, b = b, a + b
    x = 1
    for _ in range(40):
        x *= 2
    y = 1
    while y < 2 ** 40:
        y += y
    total = 0
    for i in range(100_000):
        total += i * i
    edge = STEP
    edge += 1
    under = -STEP
    under -= 2
    print(a, b, x, y, total, edge, under, STEP + STEP, STEP * STEP, -STEP - STEP)


def nested() -> None:
    hits = pairs = 0
    for i in range(30):
        for j in range(i, 30, 2):
            pairs += 1
            if (i ^ j) & 3 == 1 or i | j == 7:
                hits += i - j
    print(hits, pairs, i, j)
    big = 0
    for i in range(3000):
        for j in range(3000):
            if i == j:
                big += 1_000_000
    print(big)


def signs() -> None:
    line = []
    for i in range(-9, 10, 3):
        for j in (-4, -3, 3, 4):
            line.append((i // j, i % j, divmod(i, j)))
        k = i + 9
        line.append((i // 2, i % 2, k // 2, k % 4, k << 3, k >> 1, -k, ~k, abs(i), i / 2, k ** 2, i * 0.5))
    print(line)


def loops() -> None:
    k = 0
    while k < 50:
        k += 7
    n = 10
    for i in range(n):
        n -= 1
        i += 5
    print(k, n, i)
    for i in range(5, 5):
        print("never")
    down = [i for i in range(20, 0, -6)]
    for i in range(3):
        pass
    else:
        i += 100
    print(down, i)
    last = -1
    for i in range(100):
        last = i
        if i * i > 50:
            break
        try:
            if i == 3:
                last = 10 ** 9
                raise ValueError(i)
            last = last * 2
        except ValueError:
            last -= 1
        finally:
            last += 1
    print(last, i)


def later() -> None:
    x = 10
    late = (x * i for i in range(3))
    x = 10 ** 12
    print(list(late))
    calls = []
    for i in range(3):
        calls.append(lambda: i * x)
    print([c() for c in calls])

    def inner() -> int:
        return x * 2 + LIMIT

    print(inner(), LIMIT * LIMIT * LIMIT)
    m = 5

    def change() -> None:
        nonlocal m
        m = m * 10 ** 10

    change()
    print(m, m * 2)


def choices(flag: bool) -> None:
    a = 3 if flag else 2_000_000_000
    b = a + a
    c = a if a < 100 else 100
    d = c * 1_000_000
    half = a / 2
    text = f"{a} {c:04d} {b:,}"
    pair = (a, c)
    boxed: list[object] = [a, c, "x"]
    f: float = c
    print(a, b, c, d, half, text, pair, boxed, f, max(a, c), min(c, 7), str(c) + "!", {c: a}, c in (3, 100), c == 3.0, [c, a] < [c, a + 1])
    a = b = c + 1
    a, b = b * 2, a
    print(a, b, [a] * 2, "ab" * (b - b + 2), c.bit_length(), hash(c), isinstance(c, int), type(c).__name__)


counters(5)
grow()
nested()
signs()
loops()
later()
choices(True)
choices(False)
x = 10
y = x * 3 + 1
for x in range(4):
    y = y * 2 - x
print(x, y, table, len(table) * x, table[x], LIMIT - x)
