"""str() and format() of number enums with their own __str__."""
from enum import IntEnum, StrEnum


class P(IntEnum):
    LOW = 3
    NORMAL = 2

    def __str__(self):
        return self.name.title()


class Q(IntEnum):
    ONE = 1


class S(StrEnum):
    A = "a"

    def __str__(self):
        return "<" + self.value + ">"


things = [P.LOW, Q.ONE, S.A, 5, "x"]
for t in things:
    print(f"{t}|{t!s}|{t:>8}|" + "{}|{:>5}".format(t, t) + "|%s" % t, str(t))
print(f"{P.LOW} {P.LOW:>6} {Q.ONE} {Q.ONE:03} {S.A} {S.A:>5}", "{}".format(P.LOW), "%s" % P.LOW, str(P.NORMAL))
print(format(P.LOW), format(S.A), "%d" % P.LOW, things)
