"""Surfaces: formats, clips, parts, and blits with every blend mode."""
import binascii
import random
import pygame
from pygame import Rect, Surface, SRCALPHA


def shown(s):
    return binascii.crc32(pygame.image.tobytes(s, "RGBA" if s.get_masks()[3] else "RGB"))


def basics():
    s = Surface((10, 8))
    a = pygame.Surface((10, 8), pygame.SRCALPHA)
    print(s, a, s.get_flags(), a.get_flags(), s.get_masks(), a.get_masks(), s.get_shifts(), a.get_losses(), s.get_pitch())
    print(s.fill(5), s.fill("red", (2, 2, 50, 50)), s.fill((1, 2, 3), (-5, -5, 3, 3)), s.fill((1, 2, 3), (-5, -5, 8, 8)))
    print(s.get_at((0, 0)), a.get_at((0, 0)), s.set_at((100, 1), (1, 2, 3)), s.set_at((1, 1), (1, 2, 3, 4)), s.get_at((1, 1)), s.get_at_mapped((1, 1)))
    print(s.map_rgb((1, 2, 3)), a.map_rgb((1, 2, 3)), a.map_rgb((1, 2, 3, 4)), s.unmap_rgb(66051), a.unmap_rgb(66051))
    print(s.get_rect(), s.get_rect(center=(5, 5)), s.get_rect(topleft=(1, 2), width=5), s.get_clip(), s.set_clip((2, 2, 100, 100)), s.get_clip())
    print(s.fill("blue"), shown(s), s.set_clip(None), s.get_clip())
    sub = s.subsurface((2, 2, 4, 4))
    print(sub, sub.get_offset(), sub.get_parent() is s, s.get_parent(), sub.get_abs_parent() is s, sub.subsurface((1, 1), (2, 2)).get_abs_offset())
    sub.fill("green")
    print(shown(s), s.get_at((3, 3)), sub.get_at((0, 0)))
    s.set_alpha(100); print(s.get_alpha(), s.get_flags()); s.set_alpha(None); print(s.get_alpha())
    s.set_colorkey((1, 2, 3)); print(s.get_colorkey(), s.get_flags()); s.set_colorkey(None); print(s.get_colorkey())
    a.set_at((3, 4), (1, 1, 1, 1))
    print(a.get_bounding_rect(), a.get_bounding_rect(2), a.get_bounding_rect(min_alpha=1))
    print(s.blit(a, (0, 0)), s.blit(a, (5, 5), (0, 0, 3, 3)), s.blit(a, (-3, 2), area=(1, 1, 5, 5)), s.blit(a, Rect(1, 2, 3, 4)), s.blit(a, (1, 1), None, 8))
    print(s.blit(a, (1.7, -1.7)), s.blit(a, (0, 0), (20, 20, 5, 5)), s.blit(a, (180, 9)), s.blit(a, (0, 0), (-2, -2, 5, 5)), s.blit(s, (1, 1)))
    print(s.blits([(a, (0, 0)), (a, (1, 1), (0, 0, 2, 2)), (a, (2, 2), None, 1)]), s == s, s == s.copy())
    print(Surface((0, 0)), Surface([5, 6]), Surface((5.7, 6)), Surface(a.get_size()), a.copy().get_at((3, 4)), s.copy() is s)
    for name, f in {"at": lambda: s.get_at((0, -1)), "float": lambda: s.get_at((1.7, 1)), "three": lambda: s.get_at((1, 2, 3)), "fill": lambda: s.fill((1, 2, 3), 5),
                    "color": lambda: s.fill("x"), "sub": lambda: s.subsurface((2, 2, 40, 4)), "size": lambda: Surface("ab"), "neg": lambda: Surface((-1, 5)),
                    "conv": lambda: s.convert(), "lock": lambda: sub.blit(s, (0, 0)), "dest": lambda: s.blit(a, "x"), "rect": lambda: s.get_rect(foo=3),
                    "premul": lambda: s.premul_alpha(), "deep": lambda: Surface((3, 3), SRCALPHA, 24)}.items():
        try:
            print(name, f())
        except (ValueError, TypeError, IndexError, AttributeError, pygame.error) as e:
            print(name, type(e).__name__, e)


def pictures(rng):
    w, h = rng.randint(1, 14), rng.randint(1, 14)
    out = []
    for kind in range(7):
        if kind == 0: s = Surface((w, h))
        elif kind in (1, 4, 5): s = Surface((w, h), SRCALPHA)
        elif kind == 2: s = Surface((w, h), 0, 24)
        elif kind == 3: s = Surface((w, h), 0, 8)
        else: s = Surface((w, h), 0, 16)
        for y in range(h):
            for x in range(w):
                a = rng.choice([0, 255, rng.randint(0, 255)])
                s.set_at((x, y), rng.choice([(9, 9, 9, a), (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255), a)]))
        out.append(s)
    return out


def blits():
    rng = random.Random(4)
    flags = [0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 18]
    for n in range(12):
        from_ = pictures(rng)
        to = pictures(rng)
        for i, a in enumerate(from_):
            how = rng.randint(0, 4)
            if how == 1: a.set_alpha(rng.randint(0, 255))
            if how == 2 and i != 1: a.set_colorkey((9, 9, 9))
            if how == 3: a.set_alpha(rng.randint(0, 255)); a.set_colorkey((9, 9, 9))
            if how == 4 and rng.random() < 0.3: a.set_alpha(None)
            for j, b in enumerate(to):
                f = rng.choice(flags)
                pos = (rng.randint(-5, 9), rng.randint(-5, 9))
                area = rng.choice([None, (rng.randint(-3, 5), rng.randint(-3, 5), rng.randint(0, 9), rng.randint(0, 9))])
                before = b.copy()
                r = b.blit(a, pos, area, f)
                print(n, i, j, how, f, a.get_alpha(), a.get_colorkey(), pos, area, r, shown(b), shown(before))
                if rng.random() < 0.5:
                    f = rng.choice(flags[:-1]); c = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
                    print("fill", n, j, c, f, area, b.fill(c, area, f), shown(b))
                if rng.random() < 0.1:
                    print("self", n, j, b.blit(b, pos, area), shown(b))
                    b.scroll(pos[0] // 2, pos[1] // 2); print("scroll", shown(b))
        print("copy", [shown(s.copy()) for s in from_], [shown(s.convert(32)) for s in from_], [shown(s.convert(24)) for s in from_], shown(from_[1].premul_alpha()))
        print("made", [(s.convert(from_[1]).get_flags(), s.convert(from_[0]).get_flags(), s.convert(32).get_flags(), s.copy().get_flags()) for s in from_])


basics()
pygame.display.init()
blits()
