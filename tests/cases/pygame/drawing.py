"""Every shape of pygame.draw, also outside of the picture and its clip area."""
import binascii
import math
import random
import pygame
from pygame import Surface


def shown(s):
    return binascii.crc32(pygame.image.tobytes(s, "RGB"))


rng = random.Random(12)
s = Surface((60, 50))
small = s.subsurface((10, 8, 30, 25))


def num(a, b):
    return rng.randint(a, b)


def point():
    return (num(-15, 75), num(-15, 65))


for n in range(120):
    if n % 6 == 0:
        s.fill((num(0, 255), 5, 9))
    if n % 9 == 0:
        s.set_clip(None if n % 2 else (num(-3, 30), num(-3, 30), num(5, 40), num(5, 40)))
    t = small if n % 11 == 0 else s
    c = (num(0, 255), num(0, 255), num(0, 255))
    w = rng.choice([0, 0, 1, 1, 2, 3, 4, 5, 9, 14])
    r = (num(-10, 45), num(-10, 40), num(0, 45), num(0, 45))
    print(n, "line", pygame.draw.line(t, c, point(), point(), w), shown(s))
    print(n, "circle", w, pygame.draw.circle(t, c, point(), num(0, 30), w), shown(s))
    print(n, "ellipse", w, r, pygame.draw.ellipse(t, c, r, w), shown(s))
    print(n, "rect", w, r, pygame.draw.rect(t, c, r, w), shown(s))
    radius = rng.choice([1, 2, 3, 5, 8, 20])
    print(n, "round", w, r, radius, pygame.draw.rect(t, c, r, w, radius), shown(s))
    corners = [num(-1, 9) for _ in range(4)]
    print(n, "corners", w, r, corners, pygame.draw.rect(t, c, r, w, 2, corners[0], corners[1], corners[2], corners[3]), shown(s))
    a, b = rng.uniform(-3, 7), rng.uniform(-3, 7)
    print(n, "arc", w, r, a, b, pygame.draw.arc(t, c, r, a, b, w), shown(s))
    points = [point() for _ in range(num(3, 7))]
    print(n, "polygon", w, points, pygame.draw.polygon(t, c, points, w), shown(s))
    print(n, "lines", w, pygame.draw.lines(t, c, n % 2 == 0, points, w), shown(s))
    p, q = (rng.uniform(-5, 65), rng.uniform(-5, 55)), (rng.uniform(-5, 65), rng.uniform(-5, 55))
    print(n, "aaline", p, q, pygame.draw.aaline(s, c, p, q), shown(s))
    print(n, "aaint", pygame.draw.aaline(s, c, points[0], points[1]), shown(s))
    print(n, "aalines", points, pygame.draw.aalines(s.copy(), c, n % 2 == 0, points))
    k = [rng.random() < 0.5 for _ in range(4)]
    print(n, "quarters", w, k, pygame.draw.circle(t, c, point(), num(1, 20), w, draw_top_right=k[0], draw_top_left=k[1], draw_bottom_left=k[2], draw_bottom_right=k[3]), shown(s))
