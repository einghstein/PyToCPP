"""Filled rectangles of every size and place, with clipping, subsurfaces and other depths: the same pixels."""
import zlib

import pygame

pygame.init()


def sign(s):
    return zlib.crc32(pygame.image.tobytes(s, "RGB"))


screen = pygame.display.set_mode((700, 500))
pictures = [screen, pygame.Surface((700, 500), pygame.SRCALPHA), pygame.Surface((700, 500), 0, 24), pygame.Surface((700, 500), 0, 16)]
things = {"red": (255, 0, 0), "see": (10, 20, 30, 40), "list": [1, 2, 3], "name": "blue", "color": pygame.Color(9, 8, 7)}
for s in pictures:
    for i, (w, h) in enumerate([(1, 1), (3, 7), (30, 30), (64, 64), (317, 315), (318, 315), (700, 500), (900, 900), (0, 5), (5, 0), (-9, 9)]):
        for x, y in ((0, 0), (11, 13), (-5, -6), (690, 495), (800, 0)):
            color = list(things.values())[i % 5]
            a = s.fill(color, (x, y, w, h))
            b = pygame.draw.rect(s, (i * 20, x % 256, 90), (x + 7, y + 3, w, h))
            print(a, b, end=" ")
        print(sign(s))
    s.set_clip((50, 60, 70, 80))
    print(s.fill("green", (40, 50, 30, 30)), pygame.draw.rect(s, "white", (100, 100, 90, 90)), sign(s))
    s.set_clip(None)
    part = s.subsurface((200, 100, 50, 40))
    print(part.fill((1, 2, 3), (-5, -5, 30, 30)), pygame.draw.rect(part, (7, 7, 7), (40, 30, 30, 30)), sign(s))
for bad in ((1, 2, 300), (1, 2), (1, 2, 3, 4, 5), (-1, 0, 0), ("a", 1, 2), (1.5, 2, 3)):
    for where in ({"c": bad}, {"c": 1, "d": bad}):
        try:
            screen.fill(where[list(where)[-1]])
            print("filled", screen.get_at((0, 0)))
        except (ValueError, TypeError) as e:
            print(type(e).__name__, e)
