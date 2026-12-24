from enum import StrEnum, IntEnum
class A(StrEnum):
    X = "x"; Y = "y"
class B(IntEnum):
    P = 1; Q = 2
xs: list[int] = [B.P, 3]; print(xs, sum(xs), max(xs))
d: dict[str, int] = {A.X: B.Q, "z": 0}; print(d, d["x"], d[A.X], "x" in d)
