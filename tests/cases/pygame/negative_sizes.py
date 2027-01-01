"""Rectangles with a negative width or height: pygame draws some of them and not others."""
import pygame
pygame.init()
screen = pygame.display.set_mode((40, 30))
screen.fill((1, 2, 3))
print(pygame.image.tobytes(screen, "RGB")[:6], screen.get_at((0, 0)), screen.get_masks(), screen.get_flags(), screen.get_bitsize())
plain = pygame.Surface((40, 30))
plain.fill((1, 2, 3))
print(pygame.image.tobytes(plain, "RGB")[:6], plain.get_at((0, 0)), plain.get_masks())
screen.fill((9, 9, 9, 9))
print(pygame.image.tobytes(screen, "RGB")[:6], pygame.image.tobytes(screen, "RGB")[:6])
for s in (pygame.Surface((100, 100)),):
    for r in ((7, 3, -9, 9), (20, 20, 9, -9), (50, 50, -9, -9), (50, 50, -1, 5), (50, 50, -2, 1), (5, 5, -20, 9)):
        for w in (0, 1, 2):
            s.fill((0, 0, 0))
            got = pygame.draw.rect(s, (255, 255, 255), r, w)
            n = [(x, y) for x in range(100) for y in range(100) if s.get_at((x, y))[0]]
            print(r, w, got, len(n), n[:1], n[-1:])
        s.fill((0, 0, 0))
        got = s.fill((255, 255, 255), r)
        n = [(x, y) for x in range(100) for y in range(100) if s.get_at((x, y))[0]]
        print("fill", got, len(n), n[:1])
        got = pygame.draw.rect(s, (255, 255, 255), r, 0, 3)
        print("round", got)
