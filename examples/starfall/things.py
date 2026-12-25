"""Everything that flies."""
from __future__ import annotations

import random

import pygame
from pygame import Rect, Surface, Vector2

import art
from settings import GREEN, HEIGHT, RED, RELOAD, SHIP_SPEED, SHOT_SPEED, WIDTH


class Thing(pygame.sprite.Sprite):
    """A sprite with an exact position and a speed."""

    points = 0

    def __init__(self, image: Surface, pos: Vector2, speed: Vector2, *groups: pygame.sprite.Group):
        super().__init__(*groups)
        self.image = image
        self.pos = Vector2(pos)
        self.speed = speed
        self.rect = image.get_rect(center=pos)
        self.mask = pygame.mask.from_surface(image)

    def update(self, dt: float) -> None:
        self.pos += self.speed * dt
        self.rect.center = self.pos
        if self.gone():
            self.kill()

    def gone(self) -> bool:
        return self.rect.top > HEIGHT or self.rect.bottom < -60 or self.rect.right < -60 or self.rect.left > WIDTH + 60


class Ship(Thing):
    def __init__(self, *groups):
        super().__init__(art.ship(), Vector2(WIDTH / 2, HEIGHT - 50), Vector2(), *groups)
        self.direction = 0
        self.wait = 0.0
        self.safe = 0.0

    def update(self, dt: float) -> None:
        self.speed.x = self.direction * SHIP_SPEED
        super().update(dt)
        self.rect.clamp_ip(Rect(0, 0, WIDTH, HEIGHT))
        self.pos.x = self.rect.centerx if self.rect.left == 0 or self.rect.right == WIDTH else self.pos.x
        self.wait = max(0.0, self.wait - dt)
        self.safe = max(0.0, self.safe - dt)
        self.image.set_alpha(110 if int(self.safe * 10) % 2 else 255)

    def shoot(self, *groups) -> Shot | None:
        if self.wait > 0:
            return None
        self.wait = RELOAD
        return Shot(Vector2(self.rect.midtop), SHOT_SPEED, GREEN, *groups)


class Shot(Thing):
    def __init__(self, pos: Vector2, speed: float, color, *groups):
        super().__init__(art.shot(color), pos, Vector2(0, speed), *groups)


class Rock(Thing):
    def __init__(self, pos: Vector2, size: int, rng: random.Random, *groups):
        super().__init__(art.rock(size, rng), pos, Vector2(rng.uniform(-60, 60), rng.uniform(60, 150)), *groups)
        self.size = size
        self.points = 60 - size
        self.original = self.image
        self.angle = 0.0
        self.spin = rng.uniform(-120, 120)

    def update(self, dt: float) -> None:
        self.angle = (self.angle + self.spin * dt) % 360
        self.image = pygame.transform.rotate(self.original, self.angle)
        self.rect = self.image.get_rect(center=self.rect.center)
        self.mask = pygame.mask.from_surface(self.image)
        super().update(dt)

    def split(self, rng: random.Random, *groups) -> list[Rock]:
        if self.size < 18:
            return []
        return [Rock(self.pos + (side * self.size / 2, 0), self.size // 2, rng, *groups) for side in (-1, 1)]


class Saucer(Thing):
    points = 150

    def __init__(self, rng: random.Random, *groups):
        side = rng.choice((-1, 1))
        start = Vector2(-20 if side > 0 else WIDTH + 20, rng.randint(40, 200))
        super().__init__(art.saucer(), start, Vector2(side * 110, 0), *groups)
        self.wait = 0.8

    def update(self, dt: float) -> None:
        self.wait -= dt
        super().update(dt)

    def aim(self, target: Vector2, *groups) -> Shot | None:
        if self.wait > 0 or not 0 < self.pos.x < WIDTH:
            return None
        self.wait = 1.3
        shot = Shot(Vector2(self.rect.midbottom), 0, RED, *groups)
        shot.speed = (target - self.pos).normalize() * 230
        return shot


class Blast(pygame.sprite.Sprite):
    """An explosion: eight pictures, then it is gone."""

    _pictures: dict[int, list[Surface]] = {}

    def __init__(self, center: tuple[int, int], radius: int, *groups):
        super().__init__(*groups)
        self.pictures = self._pictures.setdefault(radius, art.blast(radius))
        self.age = 0.0
        self.image = self.pictures[0]
        self.rect = self.image.get_rect(center=center)

    def update(self, dt: float) -> None:
        self.age += dt * 16
        if self.age >= len(self.pictures):
            self.kill()
        else:
            self.image = self.pictures[int(self.age)]
