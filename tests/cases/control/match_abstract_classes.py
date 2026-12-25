"""match statements with classes from collections.abc, on values of any type."""
from collections.abc import Mapping, Sequence
from typing import Any


class Env(Mapping[str, int]):
    def __init__(self, **values: int) -> None:
        self.values_ = values

    def __getitem__(self, name: str) -> int:
        return self.values_[name]

    def __iter__(self):
        return iter(self.values_)

    def __len__(self) -> int:
        return len(self.values_)


def kind(x: Any) -> str:
    match x:
        case None:
            return "none"
        case str() as s:
            return f"text {s}"
        case Mapping() as m:
            return f"mapping of {len(m)}: {sorted(m)}"
        case Sequence():
            return f"sequence of {len(x)}"
        case int() | float():
            return "number"
        case _:
            return "other"


for value in (None, "a", {"k": 1}, Env(b=1, a=2), [1, 2], (3,), 4, 5.5, {1, 2}):
    print(kind(value))
