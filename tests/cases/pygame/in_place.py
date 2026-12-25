"""`v //= 2` changes the vector itself; names that SDL has as macros."""
from pygame import Vector2, Vector3


def anyway(v, how, by):
    w = v
    if how == 0:
        v += by
    elif how == 1:
        v -= by
    elif how == 2:
        v *= by
    elif how == 3:
        v /= by
    else:
        v //= by
    print(how, v, w, v is w)


for how in range(5):
    anyway(Vector2(7, 9), how, 2 if how > 1 else Vector2(1, 2))
    anyway(Vector3(7, 9, -5), how, 2.5 if how > 1 else (1, 2, 3))
    anyway(17, how, 2)
v = Vector2(7, 9)
w = v
v //= 2
print(v, w, v is w)


class Thing:
    def __init__(self):
        self.pos = Vector2(9, 5)
        self.items = [Vector2(4, 5), Vector2(6, 7)]


t = Thing()
keep = t.pos
t.pos //= 2
t.items[1] //= 4
t.pos += (1, 1)
print(t.pos, keep, t.items, keep is t.pos)
try:
    v //= 0
except ZeroDivisionError as e:
    print(e)
DBL_MAX = 3
HAVE_FLOAT_H = 4
MIX_CHANNELS = 8
va_list = [DBL_MAX, HAVE_FLOAT_H, MIX_CHANNELS]
AUDIO_U8 = SDL_VERSION = 2
print(va_list, AUDIO_U8 + SDL_VERSION)


def by(v: Vector2, table: dict, name: str):
    w = v
    v *= table[name]
    v += table["v"]
    v -= table["t"]
    v /= table[name]
    v //= table[name]
    print(v, w, v is w)


by(Vector2(5, 6), {"k": 3, "v": Vector2(1, 2), "t": (4, 5)}, "k")
