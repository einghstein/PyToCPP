"""Plays the demo: aims at the nearest rock and keeps out of the way of the others."""
import pygame

from game import Game, State


class Pilot:
    def __init__(self, game: Game):
        self.game = game
        self.frame = 0
        self.over_since = 0

    def events(self) -> list[pygame.event.Event]:
        self.frame += 1
        out = []
        if self.frame == 1:
            out.append(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        if self.frame in (400, 430):
            out.append(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
        if self.game.state is State.OVER:
            self.over_since += 1
            if self.over_since == 150:
                self.over_since = 0
                out += [pygame.event.Event(pygame.KEYDOWN, {"key": key}) for key in (pygame.K_RETURN, pygame.K_SPACE)]
        return out

    def direction(self) -> int:
        ship = self.game.ship
        danger = ship.rect.inflate(50, 160).move(0, -60)
        near = [s for group in (self.game.rocks, self.game.enemy_shots) for s in group if danger.colliderect(s.rect)]
        if near:
            nearest = min(near, key=lambda s: ship.pos.distance_to(s.rect.center))
            return -1 if nearest.rect.centerx >= ship.rect.centerx else 1
        targets = sorted(self.game.rocks, key=lambda s: (-s.rect.y, s.rect.x))
        if not targets:
            return 0
        away = targets[0].rect.centerx - ship.rect.centerx
        return 0 if abs(away) < 6 else 1 if away > 0 else -1
