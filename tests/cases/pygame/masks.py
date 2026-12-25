"""Masks: overlaps, outlines, components."""
import random

import pygame
from pygame.mask import Mask

pygame.init()
rng = random.Random(4)


def make(w: int, h: int, share: float) -> Mask:
    m = Mask((w, h))
    for y in range(h):
        for x in range(w):
            if rng.random() < share:
                m.set_at((x, y))
    return m


def rows(m: Mask) -> list[str]:
    w, h = m.get_size()
    return ["".join("#" if m.get_at((x, y)) else "." for x in range(w)) for y in range(h)]


for number in range(40):
    a = make(rng.randrange(4, 14, 2), rng.randrange(4, 14, 2), rng.choice([0.2, 0.5, 0.8]))
    a.set_at((0, 0))
    b = make(rng.randint(1, 150), rng.randint(1, 6), 0.2)
    c = make(rng.randint(1, 150), rng.randint(1, 6), 0.1)
    print(number, rows(a), a.count(), a.centroid(), a.angle())
    print(a.outline(), a.outline(rng.randint(1, 5)))
    print([rows(p) for p in a.connected_components()], len(a.connected_components(3)), rows(a.connected_component()))
    print(a.get_bounding_rects(), rows(a.connected_component((1, 1))))
    print(rows(a.scale((rng.randint(1, 20), rng.randint(1, 20)))))
    for _ in range(4):
        by = (rng.randint(-150, 150), rng.randint(-6, 6))
        print(by, b.overlap(c, by), b.overlap_area(c, by), rows(b.overlap_mask(c, by)))
        d = b.copy()
        d.draw(c, by)
        print(rows(d), d.count())
        d = b.copy()
        d.erase(c, by)
        print(rows(d))
        d.invert()
        print(d.count(), rows(d))
    print(pygame.image.tobytes(a.to_surface(setcolor=(1, 2, 3, 4), unsetcolor=(9, 8, 7)), "RGBA").hex())
