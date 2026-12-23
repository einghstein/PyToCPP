class Tracker:
    def __init__(self, name: str, swallow: bool = False) -> None:
        self.name = name
        self.swallow = swallow

    def __enter__(self) -> "Tracker":
        print("enter", self.name)
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        print("exit", self.name, exc_type.__name__ if exc_type else None, exc)
        return self.swallow


def early_return() -> int:
    with Tracker("ret"):
        return 42


print(early_return())

with Tracker("a") as a, Tracker("b") as b:
    print("inside", a.name, b.name)

with Tracker("s", swallow=True):
    raise ValueError("swallowed")
print("continued")

try:
    with Tracker("outer"):
        with Tracker("inner"):
            raise KeyError("boom")
except KeyError as e:
    print("caught", e)

for i in range(4):
    with Tracker(f"loop{i}"):
        if i == 1:
            continue
        if i == 2:
            break
        print("body", i)
print("done", i)
