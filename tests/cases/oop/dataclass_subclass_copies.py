from dataclasses import dataclass, asdict, replace


@dataclass
class A:
    x: int

    def d(self):
        return asdict(self)

    def r(self):
        return replace(self, x=5)


@dataclass
class B(A):
    y: int = 2
    more: list[A] | None = None


def show(a: A) -> None:
    print(asdict(a), replace(a, x=7))


b = B(1)
print(b.d())
print(b.r())
show(b)
show(A(3))
show(B(4, 5, [B(6), A(7)]))
print(replace(B(8), y=9, x=1), asdict(B(8)))
