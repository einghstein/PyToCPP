def collect(item: str, bucket: list[str] = []) -> list[str]:
    bucket.append(item)
    return bucket


print(collect("a"))
print(collect("b"))
print(collect("c", []))
print(collect("d"))

base: int = 10


def shifted(x: int, offset: int = base) -> int:
    return x + offset


base = 1000
print(shifted(1), shifted(1, base))


def tally(word: str, counts: dict[str, int] = {}) -> dict[str, int]:
    counts[word] = counts.get(word, 0) + 1
    return counts


for w in ["x", "y", "x"]:
    print(tally(w))


def make_stamp() -> int:
    print("evaluating default")
    return 7


print("before def")


def stamped(v: int = make_stamp()) -> int:
    return v


print(stamped(), stamped(), stamped(3))


def box(width: int, height: int = 2, *, fill: str = "#", pad: int = 0) -> None:
    for _ in range(height):
        print(" " * pad + fill * width)


box(3)
box(width=2, height=1, fill="*")
box(4, 1, pad=2)
