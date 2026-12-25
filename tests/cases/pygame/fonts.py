"""pygame.font: sizes and the pixels of rendered text."""
import zlib

import pygame


def show(what: str, s: pygame.Surface) -> None:
    print(what, s, s.get_flags(), s.get_colorkey(), s.get_alpha(), zlib.crc32(pygame.image.tobytes(s, "RGBA" if s.get_masks()[3] else "RGB")))


pygame.init()
screen = pygame.display.set_mode((200, 80))
font = pygame.font.Font(None, 24)
big = pygame.font.SysFont(None, 40)
print(pygame.font.get_default_font(), pygame.font.get_init(), font.get_height(), font.get_linesize(),
      font.get_ascent(), font.get_descent(), big.get_height())
for text in ("Score: 120", "", "a", "Žluťoučký kůň", "two\nlines"):
    print(repr(text), font.size(text), big.size(text))
    for smooth in (True, False):
        for back in (None, "navy"):
            show(f"{text!r} {smooth} {back}", font.render(text, smooth, (250, 200, 0), back))
    show("clear", big.render(text, True, (10, 200, 30, 90)))
print(font.metrics("aW ."))
for style in ("bold", "italic", "underline", "strikethrough"):
    setattr(font, style, True)
    print(style, getattr(font, style), font.size("style"))
    show(style, font.render("style", True, "white"))
    setattr(font, style, False)
font.set_bold(True)
print(font.get_bold(), font.get_italic(), font.bold)
label = big.render("Game over", True, "red")
screen.blit(label, label.get_rect(center=screen.get_rect().center))
show("screen", screen)
for name, test in {
    "color": lambda: font.render("x", True, "nocolor"), "text": lambda: font.render(5, True, "red"),
    "file": lambda: pygame.font.Font("/nowhere/font.ttf", 12), "null": lambda: font.render("a\0b", True, "red"),
}.items():
    try:
        print(name, test())
    except (ValueError, TypeError, OSError, pygame.error) as e:
        print(name, type(e).__name__, e)
pygame.font.quit()
print(pygame.font.get_init())
