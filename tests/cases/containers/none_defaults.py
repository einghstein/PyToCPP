from typing import Optional


def append_to(item: int, target: Optional[list[int]] = None) -> list[int]:
    if target is None:
        target = []
    target.append(item)
    return target


def find_first(items: list[str], prefix: str) -> str | None:
    for item in items:
        if item.startswith(prefix):
            return item
    return None


def greet(name: str, title: str | None = None, punct: str = "!") -> str:
    full = f"{title} {name}" if title else name
    return "Hello, " + full + punct


shared: list[int] = [0]
print(append_to(1), append_to(2), append_to(3, shared), append_to(4, shared))
print(shared)
names: list[str] = ["carol", "dan", "dora"]
for p in ["d", "c", "z", ""]:
    hit = find_first(names, p)
    print(repr(p), hit, hit is None, hit or "-")
print(greet("Ada"), greet("Ada", "Dr."), greet("Ada", punct="?"), greet("Ada", ""))

cache: dict[int, int | None] = {}
for k in range(6):
    cache[k] = k * k if k % 3 else None
print(cache)
print([v for v in cache.values() if v is not None])
print(cache.get(0), cache.get(100), cache.get(100, 5), 0 in cache)
best: Optional[int] = None
for v in [4, 9, 2, 9]:
    if best is None or v > best:
        best = v
print(best)
