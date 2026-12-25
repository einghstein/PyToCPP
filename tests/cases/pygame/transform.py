"""Pictures scaled, turned and cut, pixel by pixel."""
import random
import zlib

import pygame
from pygame import Surface, transform

pygame.init()
pygame.display.set_mode((64, 48))
rng = random.Random(12)


def make(w: int, h: int, kind: int) -> Surface:
    if kind == 0:
        s = Surface((w, h), pygame.SRCALPHA)
    elif kind == 1:
        s = Surface((w, h))
    elif kind == 2:
        s = Surface((w, h), 0, 24)
    elif kind == 3:
        s = Surface((w, h), 0, 16)
    else:
        s = Surface((w, h))
        s.set_colorkey((10, 20, 30))
    for y in range(h):
        for x in range(w):
            if rng.random() < 0.15:
                s.set_at((x, y), (10, 20, 30))
            elif rng.random() < 0.4:
                s.set_at((x, y), (200, 100, 50, 255))
            else:
                s.set_at((x, y), (rng.randrange(256), rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    return s


def show(name: str, s: Surface) -> None:
    data = pygame.image.tobytes(s, "RGBA" if s.get_masks()[3] else "RGB")
    print(name, s, s.get_flags(), s.get_colorkey(), s.get_alpha(), zlib.crc32(data))


for number in range(60):
    kind = number % 5
    w, h = rng.randint(1, 24), rng.randint(1, 24)
    pic = make(w, h, kind)
    label = f"{number} {kind} {w}x{h}"
    new = (rng.randint(1, 50), rng.randint(1, 50))
    show(label + f" scale {new}", transform.scale(pic, new))
    if kind != 3:
        show(label + f" smooth {new}", transform.smoothscale(pic, new))
    by = rng.uniform(0.1, 2.5)
    show(label + f" scale_by {by}", transform.scale_by(pic, by))
    show(label + f" scale_by2 {by}", transform.scale_by(pic, (by, 1)))
    angle = rng.choice([rng.uniform(-500, 500), rng.randint(-9, 9) * 45, rng.randint(-360, 360)])
    show(label + f" rotate {angle}", transform.rotate(pic, angle))
    show(label + f" rotozoom {angle} {by}", transform.rotozoom(pic, angle, by))
    show(label + f" zoom {by}", transform.rotozoom(pic, 0, by))
    show(label + " scale2x", transform.scale2x(pic))
    show(label + " flip", transform.flip(pic, number % 2 == 0, number % 3 == 0))
    show(label + " grey", transform.grayscale(pic))
    area = (rng.randint(-3, w - 1), rng.randint(-3, h - 1), rng.randint(1, 9), rng.randint(1, 9))
    show(label + f" chop {area}", transform.chop(pic, area))
    print(label, area, transform.average_color(pic))
    if area[0] + area[2] > 0 and area[1] + area[3] > 0:
        print(label, transform.average_color(pic, area), transform.average_color(pic, area, True))
    if w > 3 and h > 3:
        part = pic.subsurface((1, 1, w - 2, h - 3))
        show(label + " part", transform.scale(part, new))
        show(label + " part turned", transform.rotate(part, angle))
