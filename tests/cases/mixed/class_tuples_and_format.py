class B:
    def n(self): return "b"
class C(B):
    def n(self): return "c"
class D(B):
    def n(self): return "d"
for o in (C(), D()):
    print(o.n())
t = (C(), D(), B())
print([x.n() for x in t], list(t)[0].n(), sorted(t, key=lambda x: x.n())[0].n(), max(t, key=lambda x: x.n()).n())
for i, o in enumerate(t):
    print(i, o.n())
for a, o in zip("ab", t):
    print(a, o.n())

class Card:
    def __init__(self, rank, suit): self.rank, self.suit = rank, suit

def pair(a, b): return f"{a}{b}"
deck = [("a", 1), ("b", 2)]
card = Card(*deck.pop())
print(card.rank, card.suit, pair(*deck.pop()))

class Temp:
    def __init__(self, c): self.c = c
    def __format__(self, spec): return f"{self.c:{spec or '.1f'}}C"
print(f"{Temp(3)}", f"{Temp(4):.3f}")

index = "abn".index
print(sorted("banana", key=index))
try:
    None.strip()
except AttributeError as e:
    print(type(e).__name__)
