"""A picture copied inside itself, as in scrolling: in every direction, also through subsurfaces, a clip and an alpha."""
import zlib

import pygame

pygame.init()
screen = pygame.display.set_mode((97, 61))


def paint(s):
    for y in range(s.get_height()):
        for x in range(s.get_width()):
            s.set_at((x, y), ((x * 37 + y * 11) % 256, (x * 5 + y * 71) % 256, (x * y) % 256, (x * 3 + y * 7) % 256))


def sign(s):
    return zlib.crc32(pygame.image.tobytes(s, "RGB"))


moves = [(0, 1), (0, -1), (1, 0), (-1, 0), (3, 5), (-4, 6), (7, -2), (-3, -9), (0, 0), (40, 30), (0, 60)]
for s in (screen, pygame.Surface((97, 61)), pygame.Surface((97, 61), 0, 24), pygame.Surface((97, 61), pygame.SRCALPHA)):
    out = []
    for move in moves:
        paint(s)
        rect = s.blit(s, move)
        out.append((tuple(rect), sign(s)))
    for move in moves:
        paint(s)
        s.blit(s, (10 + move[0], 8 + move[1]), (10, 8, 50, 40))
        out.append(sign(s))
    for move in moves:
        paint(s)
        s.scroll(*move)
        out.append(sign(s))
    print(s.get_bitsize(), out)
