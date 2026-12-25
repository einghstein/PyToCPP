"""Masks made from pictures of many widths."""
import random
import zlib

import pygame

rng = random.Random(5)
pygame.init()
total = 0
for n in range(300):
    w, h = rng.choice([1, 5, 63, 64, 65, 130]), rng.randint(1, 5)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        for x in range(w):
            s.set_at((x, y), (1, 2, 3, rng.randrange(256)))
    for limit in (127, 0, 255, -1, 300, rng.randrange(256)):
        m = pygame.mask.from_surface(s, limit)
        print(n, w, h, limit, m.count(), m.centroid(), zlib.crc32(pygame.image.tobytes(m.to_surface(), "RGBA")))
    if n % 3 == 0:
        k = pygame.Surface((w, h))
        k.set_colorkey((1, 1, 1))
        k.fill((1, 1, 1), (0, 0, w // 2, h))
        print(pygame.mask.from_surface(k).count(), pygame.mask.from_surface(k.convert(24)).count())
