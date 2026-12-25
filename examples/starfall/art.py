"""The pictures and sounds, made by the program itself."""
import math
import struct

import pygame
from pygame import Color, Surface, Vector2

from settings import BLUE, GREY, RED, WHITE, YELLOW


def ship() -> Surface:
    s = Surface((36, 40), pygame.SRCALPHA)
    pygame.draw.polygon(s, BLUE, [(18, 0), (34, 36), (18, 28), (2, 36)])
    pygame.draw.polygon(s, WHITE, [(18, 0), (34, 36), (18, 28), (2, 36)], 2)
    pygame.draw.circle(s, YELLOW, (18, 18), 4)
    return s


def rock(size: int, rng) -> Surface:
    s = Surface((size * 2, size * 2), pygame.SRCALPHA)
    middle = Vector2(size, size)
    corners = [middle + Vector2(size * rng.uniform(0.7, 1.0), 0).rotate(angle) for angle in range(0, 360, 40)]
    shade = Color("sienna").lerp(GREY, rng.random())
    pygame.draw.polygon(s, shade, corners)
    pygame.draw.aalines(s, WHITE, True, corners)
    return s


def saucer() -> Surface:
    s = Surface((44, 22), pygame.SRCALPHA)
    pygame.draw.ellipse(s, RED, (0, 8, 44, 12))
    pygame.draw.ellipse(s, GREY, (12, 0, 20, 14))
    pygame.draw.arc(s, WHITE, (0, 8, 44, 12), math.pi, math.tau, 2)
    return s


def shot(color: Color) -> Surface:
    s = Surface((4, 14))
    s.fill(color)
    return s


def blast(radius: int) -> list[Surface]:
    """The pictures of an explosion, one after the other."""
    pictures = []
    for step in range(8):
        s = Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        part = (step + 1) / 8
        color = YELLOW.lerp(RED, part)
        color.a = int(255 * (1 - part * 0.8))
        pygame.draw.circle(s, color, (radius, radius), int(radius * part), max(1, radius // 4))
        pictures.append(s)
    return pictures


def tone(start: float, end: float, seconds: float, volume: float = 0.3) -> pygame.mixer.Sound:
    """A beep that glides from one pitch to another."""
    rate, _, channels = pygame.mixer.get_init()
    count = int(rate * seconds)
    samples = bytearray()
    turn = 0.0
    for i in range(count):
        part = i / count
        turn += (start + (end - start) * part) / rate
        level = int(32000 * volume * (1 - part) * math.sin(turn * math.tau))
        samples += struct.pack("<h", level) * channels
    return pygame.mixer.Sound(buffer=bytes(samples))
