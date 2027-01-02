"""The rectangle that blit() returns, at every edge, with cut areas and clips, for every kind of picture."""
import zlib

import pygame

pygame.init()
screen = pygame.display.set_mode((20, 16))
plain = pygame.Surface((8, 6))
plain.fill((200, 100, 50))
keyed = plain.copy()
keyed.set_colorkey((1, 2, 3))
half = plain.copy()
half.set_alpha(90)
clear = pygame.Surface((8, 6), pygame.SRCALPHA)
clear.fill((9, 90, 200, 120))
deep = pygame.Surface((8, 6), 0, 24)
areas = [None, (-3, 0, 3, 4), (-3, -2, 7, 9), (2, 1, 3, 3), (7, 5, 9, 9), (8, 0, 4, 4), (0, 6, 4, 4), (1, 1, 0, 3), (-9, -9, 30, 30), (0, 0, -2, 3)]
places = [(0, 0), (8, -2), (-8, 3), (-7, -5), (20, 3), (19, 15), (5, 16), (-30, 40), (11, 7)]
for clip in (None, (4, 3, 9, 7), (0, 0, 0, 0)):
    screen.set_clip(clip)
    for name, s in (("plain", plain), ("keyed", keyed), ("half", half), ("clear", clear), ("deep", deep)):
        for area in areas:
            screen.fill((0, 0, 0))
            out = []
            for place in places:
                r = screen.blit(s, place, area)
                out.append(tuple(r))
            print(clip, name, area, out, zlib.crc32(pygame.image.tobytes(screen, "RGB")))
