"""Default values of class methods that are called through a subclass."""


def note(text: str) -> str:
    print("evaluated", text)
    return text


class Base:
    made: list[str] = []

    @classmethod
    def make(cls, n: int = 3, *, up: bool = False, seen: list[int] = [], label: str = note("label")) -> str:
        seen.append(n)
        return f"{cls.__name__} {n} {up} {seen} {label}"


class Derived(Base):
    pass


class Far(Derived):
    pass


print(Base.make(), "|", Derived.make(), "|", Derived.make(5, up=True), "|", Far.make(6, label="own"))
print(Base.make(seen=[]), Far().make(1))
make = Derived.make
print(make(8), make(n=9, up=True))
