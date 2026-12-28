"""Classes based on tuple whose __new__ gives them a fixed length."""
from typing import Optional


class Token(tuple[str, Optional[str]]):
    pos: int

    def __new__(cls, kind: str, text: Optional[str], pos: int) -> "Token":
        obj = tuple.__new__(cls, (kind, text))
        obj.pos = pos
        return obj

    def __repr__(self) -> str:
        return f"<{self.kind} {self[1]!r} at {self.pos}>"

    @property
    def kind(self) -> str:
        return self[0]

    def is_mark(self, *marks: str) -> bool:
        return self[0] == "MARK" and self[1] in marks


class End(Token):
    def __new__(cls, pos: int) -> "End":
        return Token.__new__(cls, "END", None, pos)


class Pair(tuple):
    """a, b"""

    def __new__(cls, a, b=0):
        return super().__new__(cls, (a, b))

    def total(self):
        return self[0] + self[1]


def show(x: object) -> str:
    return "tuple" if isinstance(x, tuple) else type(x).__name__


tokens = [Token("MARK", "*", 3), Token("S", " ", 4), End(9)]
print(tokens, [t.kind for t in tokens], [t.is_mark("+", "*") for t in tokens])
star = tokens[0]
print(star == ("MARK", "*"), ("MARK", "*") == star, star != ("MARK", "+"), star in [("S", "x"), ("MARK", "*")], star == Token("MARK", "*", 99))
kind, text = tokens[1]
print(kind, repr(text), list(tokens[2]), len(star), star[-1], star[0:1], "*" in star, star.count("*"), star.pos)
print({star: 1}[("MARK", "*")], {("S", " "): 2}[tokens[1]], hash(star) == hash(("MARK", "*")), star < tokens[1], sorted([tokens[1], star])[0])
print(Pair(1, 2), Pair(4), Pair(1, 2).total(), Pair(1, 2) == (1, 2), sorted([Pair(2, 1), Pair(1, 5)]), max(Pair(3, 8)), tuple(Pair(5, 6)))
print(show(star), show(Pair(1, 1)), show([1]), isinstance(Pair(1), Pair), "%s-%s" % Pair(7, 8), bool(Pair(0)))
