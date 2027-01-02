"""Every blend mode between pictures of different layouts, at odd sizes and places, compared by checksums."""
import zlib

import pygame

MODES = [0, pygame.BLEND_RGB_ADD, pygame.BLEND_RGB_SUB, pygame.BLEND_RGB_MULT, pygame.BLEND_RGB_MIN, pygame.BLEND_RGB_MAX,
         pygame.BLEND_RGBA_ADD, pygame.BLEND_RGBA_SUB, pygame.BLEND_RGBA_MULT, pygame.BLEND_RGBA_MIN, pygame.BLEND_RGBA_MAX,
         pygame.BLEND_PREMULTIPLIED]


def noise(size, seed):
    """Bytes that look random, with many 0 and 255 among them."""
    out = []
    for _ in range(size):
        seed = (seed * 1103515245 + 12345) % 2147483648
        v = seed >> 16 & 255
        out.append(0 if v < 40 else 255 if v > 215 else v)
    return bytes(out)


def make(kind, w, h, seed):
    if kind == "rgba":  # red first in memory, as in loaded pictures
        return pygame.image.frombytes(noise(w * h * 4, seed), (w, h), "RGBA")
    if kind == "rgb":
        return pygame.image.frombytes(noise(w * h * 3, seed), (w, h), "RGB")
    if kind == "argb":
        return pygame.image.frombytes(noise(w * h * 4, seed), (w, h), "RGBA").convert_alpha()
    plain = pygame.image.frombytes(noise(w * h * 3, seed), (w, h), "RGB").convert()
    if kind == "keyed":
        plain.fill((10, 20, 30), (1, 1, w // 2, h // 2))
        plain.set_colorkey((10, 20, 30))
    return plain


def check(s):
    return zlib.crc32(pygame.image.tobytes(s, "RGBA" if s.get_flags() & pygame.SRCALPHA else "RGB"))


pygame.init()
pygame.display.set_mode((50, 50))
for to_kind in ("plain", "argb", "rgba"):
    for from_kind in ("plain", "argb", "rgba", "rgb", "keyed"):
        sums = []
        for mode in MODES:
            if mode == pygame.BLEND_PREMULTIPLIED and from_kind in ("plain", "rgb", "keyed"):
                continue
            total = 0
            for w, h, x, y in ((37, 9, 3, 4), (8, 8, -3, -2), (5, 3, 30, 12), (1, 1, 7, 7), (20, 20, 28, 9)):
                target = make(to_kind, 41, 17, 5)
                target.blit(make(from_kind, w, h, w * 7 + h), (x, y), special_flags=mode)
                total = total * 31 + check(target)
            sums.append(total % 1000003)
        print(to_kind, from_kind, *sums)

for alpha in (0, 1, 77, 200, 255):
    for kind in ("argb", "rgba", "plain"):
        for to_kind in ("plain", "argb"):
            s = make(kind, 23, 11, 3)
            s.set_alpha(alpha)
            target = make(to_kind, 41, 17, 9)
            target.blit(s, (2, 3), (1, 0, 21, 10))
            print(alpha, kind, to_kind, check(target))

for kind in ("plain", "argb", "rgba"):
    for mode in MODES[1:11]:
        s = make(kind, 29, 7, 8)
        s.set_clip((2, 1, 25, 5))
        print(kind, mode, s.fill((200, 90, 31, 120), (-3, 0, 20, 40), mode), s.fill((7, 255, 0), None, mode), check(s))
