"""The same text drawn many times: always a new picture, always the same pixels, whatever happened before."""
import zlib

import pygame

pygame.init()
screen = pygame.display.set_mode((300, 200))
font = pygame.font.Font(None, 28)
other = pygame.font.Font(None, 40)


def sign(s):
    return (s.get_size(), s.get_bitsize(), s.get_flags(), s.get_pitch(), s.get_alpha(), s.get_colorkey(), s.get_masks(),
            zlib.crc32(pygame.image.tobytes(s, "RGBA")))


a = font.render("Score: 10", True, (250, 200, 10))
b = font.render("Score: 10", True, (250, 200, 10))
print(a is b, sign(a) == sign(b), sign(a))
b.fill((1, 2, 3, 4))
b.set_alpha(77)
c = font.render("Score: 10", True, (250, 200, 10))
print(sign(c) == sign(a), sign(b) == sign(a), c.get_at((3, 9)) == a.get_at((3, 9)))
a.fill((0, 0, 0, 0))
print(sign(font.render("Score: 10", True, (250, 200, 10))) == sign(c))
texts = ["Score: 10", "", " ", "Ž škoda 5 €", "x" * 400, b"bytes", None, "a\tb"]
for turn in range(3):
    for text in texts:
        for color in ("red", (0, 0, 255), (0, 0, 255, 9), pygame.Color(1, 2, 3), [9, 9, 9]):
            one = [font.render(text, smooth, color) for smooth in (True, False, 1, 0)]
            one.append(font.render(text, True, color, (5, 5, 5)))
            one.append(other.render(text, True, color))
            if turn != 1 or text == "Score: 10":
                print([sign(s)[-1] for s in one])
plain = sign(font.render("style", True, "white"))
for name in ("bold", "italic", "underline", "strikethrough"):
    setattr(font, name, True)
    styled = sign(font.render("style", True, "white"))
    print(name, styled == plain, sign(font.render("style", True, "white")) == styled)
    setattr(font, name, False)
    print(sign(font.render("style", True, "white")) == plain)
for i in range(100):
    font.render(str(i), True, "white")
print([sign(font.render(str(i), True, "white"))[-1] for i in range(0, 100, 9)])
pictures = [font.render("kept", True, "green") for _ in range(5)]
for i, p in enumerate(pictures):
    screen.blit(p, (i * 20, i * 30))
    screen.blit(p.convert_alpha(), (i * 20 + 90, i * 30))
print(zlib.crc32(pygame.image.tobytes(screen, "RGB")))
del font
print(sign(pictures[0]) == sign(pictures[4]))
pygame.font.quit()
try:
    other.render("Score: 10", True, "red")
except pygame.error as e:
    print("error", e)
print(sign(pictures[1]) == sign(pictures[2]))
