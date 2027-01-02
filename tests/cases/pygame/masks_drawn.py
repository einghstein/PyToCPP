"""Mask.to_surface() with every choice of colours and places, and Mask.outline() of many shapes."""
import random
import zlib

import pygame

pygame.init()
pygame.display.set_mode((30, 30))
random.seed(12)


def sign(s):
    return zlib.crc32(pygame.image.tobytes(s, "RGBA" if s.get_flags() & pygame.SRCALPHA else "RGB")) & 0xffffff


def shape(w, h, much):
    m = pygame.mask.Mask((w, h))
    for y in range(h):
        for x in range(w):
            if random.random() < much:
                m.set_at((x, y))
    return m


masks = [shape(w, h, much) for w, h in ((1, 1), (5, 9), (64, 3), (65, 20), (130, 7)) for much in (0, 0.1, 0.5, 0.9, 1)]
for m in masks:
    print(m.get_size(), m.count(), len(m.outline()), m.outline()[:12], m.outline(3)[-5:], sign(m.to_surface()))
for bits, flags in ((32, pygame.SRCALPHA), (32, 0), (24, 0), (16, 0)):
    for m in masks[1::4]:
        out = []
        for on in ("red", (1, 2, 3, 4), None):
            for off in ("blue", (9, 8, 7, 100), None):
                for dest in ((0, 0), (-3, 2), (15, -4), (50, 50), (-200, 0), pygame.Rect(4, 4, 2, 2)):
                    s = pygame.Surface((20, 12), flags, bits)
                    s.fill((40, 50, 60))
                    m.to_surface(s, setcolor=on, unsetcolor=off, dest=dest)
                    out.append(sign(s))
        print(bits, flags, m.get_size(), out)
part = pygame.Surface((40, 40))
masks[18].to_surface(part.subsurface((5, 6, 20, 20)), dest=(-2, 1), setcolor="green")
print(sign(part))
