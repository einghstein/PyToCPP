"""Alpha, colorkey and run-length encoding of surfaces of every depth."""
import pygame
from pygame import SRCALPHA, RLEACCEL, Surface

pygame.init()
pygame.display.set_mode((9, 9))
for name in ("32", "a32", "24", "16", "8", "a16"):
    for first in (None, 255, 254, 0, 300, -5):
        for key in (False, True):
            for order in range(3):
                for flag in (0, RLEACCEL):
                    s = Surface((4, 4), SRCALPHA if name[0] == "a" else 0, int(name.lstrip("a")))
                    s.fill((10, 20, 30))
                    if order and key:
                        s.set_colorkey((0, 0, 0))
                    s.set_alpha(first, flag)
                    if order == 2:
                        s.set_alpha(first, flag)
                    if key and not order:
                        s.set_colorkey((0, 0, 0), flag)
                    t = Surface((4, 4))
                    t.fill((200, 100, 50))
                    t.blit(s, (0, 0))
                    print(name, first, key, order, flag, s.get_alpha(), s.get_flags(), s.get_blendmode(), s.get_colorkey(), t.get_at((1, 1)))
