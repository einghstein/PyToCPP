"""pygame.Color."""
import random
import pygame
from pygame import Color


def attempt(name, f):
    try:
        print(name, f())
    except (TypeError, ValueError, IndexError, AttributeError) as e:
        print(name, type(e).__name__, e)


c = Color(255, 0, 10)
print(c, str(c), repr(c), c.r, c.g, c.b, c.a, len(c), tuple(c), list(c), c[0], c[-1])
for value in ("red", "Dark Red", "#ff00ff", "#ff00ff80", "0x11223344", "0X112233", "LightGoldenRod3", "grey50"):
    print(value, Color(value), pygame.Color(value).hsva)
print(Color(0x11223344), Color((1, 2, 3)), Color([1, 2, 3, 4]), Color(c), Color(1.9, 2, 3))
print(c == (255, 0, 10, 255), c == (255, 0, 10), c == "red", c == Color(255, 0, 10), c != (1, 2, 3), c == [255, 0, 10])
print(c + Color(5, 5, 5), c - Color(5, 5, 5, 0), c * Color(2, 2, 2, 2), c // Color(2, 2, 2, 2), c % Color(2, 3, 4, 5), ~c)
print(int(c), c.hsva, c.hsla, c.cmy, c.i1i2i3, c.normalize(), c.lerp((0, 0, 0), 0.3), c.grayscale(), c.premul_alpha(), c.correct_gamma(0.5))
c.r = 7
c.g += 20
c[2] = 99
c.a = 128
r, g, b, a = c
print(c, r, g, b, a, c.premul_alpha(), max(c), 99 in c)
c.update(1, 2, 3)
print(c)
c.update("blue")
print(c)
c.hsva = (120, 50, 50, 100)
print(c)
for i in range(0, 361, 30):
    c.hsva = (i, 100, 100, 100)
    d = Color(0)
    d.hsla = (i, 60, 40, 50)
    print(i, c, d, end="; ")
print()
attempt("nope", lambda: Color("nope"))
attempt("hex", lambda: Color("#12345"))
attempt("big", lambda: Color(300, 0, 0))
attempt("two", lambda: Color(1, 2))
attempt("pair", lambda: Color((1, 2)))
attempt("none", lambda: Color(None))
attempt("index", lambda: c[4])
attempt("hash", lambda: hash(c))
attempt("attr", lambda: getattr(c, "x"))
attempt("lerp", lambda: c.lerp("red", 2))


def store(name, value):
    def go():
        setattr(c, name, value)
        return c
    return go


attempt("r", store("r", 256))
attempt("r2", store("r", -1))
attempt("hsv", store("hsva", (400, 1, 1)))
things = [Color("red"), 5, "x"]
x = things[0]
print(x, x.r, x.hsva, x.lerp("blue", 0.5), x[1], x == Color("red"), x + Color(1, 1, 1), list(x))
rng = random.Random(3)
total = 0
for _ in range(3000):
    a, b = (Color(*(rng.randint(0, 255) for _ in range(4))) for _ in range(2))
    amount = rng.random()
    parts = [a + b, a - b, a * b, a // b, a % b, ~a, a.lerp(b, amount), a.grayscale(), a.premul_alpha(), a.correct_gamma(amount * 3),
             a.hsva, a.hsla, a.cmy, a.i1i2i3, a.normalize(), int(a)]
    d = Color(0)
    d.hsva = (amount * 360, amount * 100, rng.random() * 100, 100)
    parts.append(d)
    d.hsla = (rng.random() * 360, amount * 100, rng.random() * 100, amount * 100)
    parts.append(d)
    d.cmy = (amount, 1 - amount, 0.5)
    parts.append(d)
    total = (total * 31 + sum(ord(ch) * i for i, ch in enumerate(repr(parts), 1))) % 1000000007
print(total)
