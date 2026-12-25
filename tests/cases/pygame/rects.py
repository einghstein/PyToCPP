"""pygame.Rect."""
import random
import pygame
from pygame import Rect, Vector2
from pygame.locals import *


class Thing:
    def __init__(self, name, rect):
        self.name = name
        self.rect = rect

    def __repr__(self):
        return f"Thing({self.name})"


def basics():
    r = pygame.Rect(10, 20, 30, 40)
    print(r, r.center, r.topleft, r.bottomright, r.midtop, r.size, r.w, r.right)
    r.x += 5
    r.y -= 2.7
    r.center = (100, 100)
    print(r)
    r.midbottom = 50.9, 60.2
    print(r, r.bottom, r.centerx)
    r.right = 7
    r.size = (3, 4)
    r.width *= 3
    r.height //= 2
    print(r, list(r), tuple(r), len(r), bool(r), bool(Rect(0, 0, 0, 5)))
    x, y, w, h = r
    print(x, y, w, h, r[0], r[-1], r == (x, y, w, h), r != Rect(1, 2, 3, 4), 9 in r, sum(r))
    r[2] = 77
    print(r, r.copy() is r, r.copy() == r, K_a, QUIT)
    a, b = Rect((0, 0), (50, 50)), Rect((25, 25, 50, 50))
    print(a.colliderect(b), a.clip(b), a.union(b), a.contains(b), a.collidepoint(3, 4), a.collidepoint((50, 4)))
    print(a.move(3, 4), a.move((3, 4.9)), a.inflate(5, -5), b.clamp(a), a.fit(b), a.scale_by(2), a.scale_by(0.5, 3))
    a.move_ip(1, 1); a.inflate_ip(2, 2); a.clamp_ip((0, 0, 40, 40)); a.union_ip(b)
    print(a, a.unionall([b, (1, 2, 3, 4)]), a.collidelist([(500, 0, 1, 1), b]), a.collidelistall([b, a, (999, 1, 1, 1)]))
    print(a.clipline(0, 0, 500, 500), a.clipline((0, 0), (1, 1)), a.clipline(((0, 9), (99, 30))))
    things = [Thing("a", Rect(0, 0, 5, 5)), Thing("b", b), Thing("c", a)]
    print(a.collideobjects(things, key=lambda t: t.rect), a.collideobjectsall(things, key=lambda t: t.rect))
    print(Rect(things[1]), a.colliderect(things[0]), Rect(1, 1, 1, 1).collideobjects([a, b]))
    print(a.collidedict({(0, 0, 9, 9): "zero", (40, 40, 9, 9): "forty"}), a.collidedictall({"q": b, "z": a}, True))
    v = Vector2(3.7, 4.2)
    r.topleft = v
    print(r, r.collidepoint(v), r.move(v), r.move(*v))
    n = Rect(5, 5, -3, -4)
    print(n.center, n.right, end=" ")
    n.normalize()
    print(n)


def errors():
    r = Rect(1, 2, 3, 4)
    for name, test in {
        "make": lambda: Rect("abc"), "two": lambda: Rect(1, 2), "center": lambda: setattr(r, "center", 5),
        "move": lambda: r.move("x", 1), "index": lambda: r[7], "hash": lambda: hash(r), "order": lambda: r < 5,
        "attribute": lambda: getattr(r, "nothing"), "set": lambda: setattr(r, "nothing", 1), "list": lambda: r.collidelist([1, 2]),
        "in": lambda: "x" in r,
    }.items():
        try:
            print(name, test())
        except (TypeError, IndexError, AttributeError, ValueError) as e:
            print(name, type(e).__name__, e)


def dynamic():
    values = [Rect(1, 2, 3, 4), "text", 5]
    r = values[0]
    print(r.center, r.bottomright, r.move(1, 2), r.colliderect((0, 0, 9, 9)), r.x, r[1], len(r), list(r), r)
    r.x += 10
    r.center = (0, 0)
    r.update(5, 6, 7, 8)
    print(r, r == (5, 6, 7, 8), r > (1, 1, 1, 1), r.collidelist([(0, 0, 9, 9)]), r.contains(5, 6, 1, 1))
    for v in r:
        print(v, end=" ")
    print()


def many():
    rng = random.Random(7)
    def one():
        return Rect(*(rng.randint(-20, 20) for _ in range(4)))
    total = 0
    for _ in range(4000):
        a, b = one(), one()
        x, y = rng.randint(-20, 20), rng.uniform(-20, 20)
        parts = [a.clip(b), a.union(b), a.clamp(b), a.inflate(x, y), a.scale_by(abs(y) / 7), a.move(x, y), a.center]
        if b.w and b.h and a.w and a.h:
            parts.append(a.fit(b))
        parts += [a.colliderect(b), a.contains(b), a.collidepoint(x, y), a < b, a <= b, a > b, a == b]
        c = a.copy(); c.normalize(); c.center = (x, y); parts.append(c)
        c = a.copy(); c.midright = b.topleft; parts.append(c); c.bottom = x; parts.append(c.midtop)
        total = (total * 31 + sum(ord(ch) * i for i, ch in enumerate(repr(parts), 1))) % 1000000007
    print(total)


basics()
errors()
dynamic()
many()
