"""pygame.transform with many sizes, angles and pixel formats: each pixel as in pygame."""
import random
import zlib

import pygame
import pygame.transform as t

pygame.init()
pygame.display.set_mode((50, 50))
random.seed(4)


def sign(s):
    return zlib.crc32(pygame.image.tobytes(s, "RGBA" if s.get_flags() & pygame.SRCALPHA else "RGB")) & 0xffffff


def picture(w, h, *how):
    s = pygame.Surface((w, h), *how)
    for y in range(h):
        for x in range(w):
            s.set_at((x, y), (random.randrange(256), random.choice((0, 255, 128, 77)), (x * 9 + y) % 256, random.randrange(256)))
    return s


formats = [(pygame.SRCALPHA,), (0, 32), (0, 24), (0, 16), (0, 8)]

for w, h in ((1, 1), (2, 1), (1, 3), (7, 5), (16, 16), (33, 20), (64, 47)):
    for how in formats:
        s = picture(w, h, *how)
        out = [(r.get_size(), sign(r)) for r in (t.rotate(s, a) for a in (0, 90, 180, 270, -90, 360, 450, 1, 33, 45, 89.9, 91, 135, 179.5, 200, 271, 345.25, -20))]
        print(w, h, how, out)
        out = [sign(t.scale(s, size)) for size in ((w, h), (w * 2, h * 2), (w * 3 + 1, h), (w, h * 5 - 1), (max(1, w // 2), max(1, h // 3)), (100, 1), (1, 90), (0, 5))]
        print(out, sign(t.flip(s, True, False)), sign(t.flip(s, False, True)), sign(t.flip(s, True, True)))
        if how[-1] not in (16, 8):
            print([sign(t.smoothscale(s, size)) for size in (
                (w, h), (w * 2, h * 2), (w * 3 + 1, h), (w, h * 5 - 1), (max(1, w // 2), max(1, h // 3)), (max(1, w - 1), h + 1), (w + 1, max(1, h - 1)), (100, 90))])
        if how[-1] in (pygame.SRCALPHA, 32):
            print([(r.get_size(), sign(r)) for r in (t.rotozoom(s, a, z) for a in (0, 1, 33, 90, 180, 200.5, -45) for z in (0.3, 1, 1.7))])
s = picture(40, 30, pygame.SRCALPHA)
plain = picture(40, 30, 0, 32)
for source in (s, plain):
    for dest in (pygame.Surface((60, 50), pygame.SRCALPHA), pygame.Surface((60, 50), 0, 32)):
        t.smoothscale(source, (60, 50), dest)
        one = sign(dest)
        t.scale(source, (60, 50), dest)
        print(one, sign(dest))
part = plain.subsurface((5, 5, 20, 20))
print([sign(r) for r in (t.rotate(part, 40), t.rotate(part, 90), t.scale(part, (33, 41)), t.smoothscale(part, (9, 50)), t.rotozoom(part, 12, 2))])
for angle in (0.1, 12.3, 77.77, 89.99999, 90.00000001, 359.9999999, 1e7 + 0.3, -1e-9):
    r, z = t.rotate(s, angle), t.rotozoom(s, angle, 1.1)
    print(angle, r.get_size(), sign(r), z.get_size(), sign(z))
turned = pygame.Surface((60, 50), 0, 32, (255, 65280, 16711680, 0))
for source in (s, plain):
    t.smoothscale(source, (60, 50), turned)
    print(sign(turned))
drawn = pygame.Surface((40, 30), 0, 32)
drawn.fill((10, 20, 30))
drawn.blit(s, (3, 3))
pygame.draw.circle(drawn, "red", (20, 15), 9)
seen = pygame.Surface((60, 50), pygame.SRCALPHA)
t.smoothscale(drawn, (60, 50), seen)
print(sign(seen), seen.get_at((1, 1)), seen.get_at((30, 25)))
whole = picture(60, 40, pygame.SRCALPHA)  # from one part of a picture to another, overlapping or not
for a, b in (((0, 0, 20, 10), (20, 10, 40, 30)), ((0, 0, 30, 20), (30, 20, 30, 20)), ((0, 0, 60, 10), (0, 10, 60, 30)), ((0, 0, 20, 20), (0, 20, 40, 20))):
    t.scale(whole.subsurface(a), b[2:], whole.subsurface(b))
    print(sign(whole))
    t.smoothscale(whole.subsurface(a), b[2:], whole.subsurface(b))
    print(sign(whole))
