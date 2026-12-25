"""Classes built on collections.abc: the base class supplies the missing methods."""
from collections.abc import Iterator, Mapping, MutableMapping, MutableSequence, Sequence


class Countdown(Iterator[int]):
    def __init__(self, start: int) -> None:
        self.left = start

    def __next__(self) -> int:
        if self.left <= 0:
            raise StopIteration
        self.left -= 1
        return self.left + 1


class Window(Sequence[str]):
    def __init__(self, items: list[str]) -> None:
        self.items = items

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> str:
        return self.items[index]


class Stack(MutableSequence[int]):
    def __init__(self, *items: int) -> None:
        self.data = list(items)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, index: int) -> int:
        return self.data[index]

    def __setitem__(self, index: int, value: int) -> None:
        self.data[index] = value

    def __delitem__(self, index: int) -> None:
        del self.data[index]

    def insert(self, index: int, value: int) -> None:
        self.data.insert(index, value)

    def __repr__(self) -> str:
        return f"Stack{tuple(self.data)}"


class Env(Mapping[str, int]):
    def __init__(self, values: dict[str, int], outer: "Env | None" = None) -> None:
        self.values_ = values
        self.outer = outer

    def __getitem__(self, name: str) -> int:
        if name in self.values_:
            return self.values_[name]
        if self.outer is not None:
            return self.outer[name]
        raise KeyError(name)

    def __iter__(self) -> Iterator[str]:
        yield from self.values_
        if self.outer is not None:
            for name in self.outer:
                if name not in self.values_:
                    yield name

    def __len__(self) -> int:
        return sum(1 for _ in self)


class Lower(MutableMapping[str, str]):
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def __getitem__(self, key: str) -> str:
        return self.store[key.lower()]

    def __setitem__(self, key: str, value: str) -> None:
        self.store[key.lower()] = value

    def __delitem__(self, key: str) -> None:
        del self.store[key.lower()]

    def __iter__(self) -> Iterator[str]:
        return iter(self.store)

    def __len__(self) -> int:
        return len(self.store)


print(list(Countdown(4)), sum(Countdown(5)), next(iter(Countdown(9))))
w = Window(["a", "b", "c", "b"])
print(list(w), list(reversed(w)), "b" in w, "z" in w, w.index("b"), w.count("b"), len(w), w[-1])
print(w.index("b", 2), [x.upper() for x in w])
try:
    w.index("q")
except ValueError as e:
    print("ValueError", e)
s = Stack(3, 1, 2)
s.append(7)
s.extend([8, 9])
print(s, s.pop(), s.pop(0), s)
s.reverse()
s.remove(7)
s += [5, 6]
print(s, 5 in s, len(s))
try:
    s.remove(77)
except ValueError as e:
    print("ValueError", e)
s.clear()
print(s, bool(s))
try:
    s.pop()
except IndexError as e:
    print("IndexError", e)
env = Env({"x": 1, "y": 2}, Env({"y": 20, "z": 30}))
print(dict(env), len(env), "z" in env, "q" in env, env.get("z"), env.get("q"), env.get("q", -1))
print(list(env.keys()), list(env.values()), list(env.items()))
print(sorted(env.items(), key=lambda kv: -kv[1]), env == Env({"x": 1, "y": 2, "z": 30}), env != Env({}))
for name, value in env.items():
    print(name, value, end="; ")
print()
low = Lower()
low["Ab"] = "1"
low.update({"CD": "2", "eF": "3"})
low.update(gh="4")
print(dict(low), low.setdefault("AB", "9"), low.setdefault("new", "5"), low.pop("cd"), low.pop("cd", "gone"))
try:
    low.pop("cd")
except KeyError as e:
    print("KeyError", e)
key, value = low.popitem()
print(key, value, len(low), "GH" in low)
del low["GH"]
low.clear()
print(len(low), list(low))
print(max(w), min(s, default=None), sorted(w), ", ".join(w), [*w], {**low}, tuple(env))


def show(first: str, **rest: int) -> str:
    return f"{first} {sorted(rest.items())}"


print(show("env", **env), {"w": 0, **env, "x": 5})
