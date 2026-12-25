"""The rules."""
import random
from enum import Enum, auto

import pygame
from pygame import Surface, Vector2

import art
from settings import BLACK, GREEN, GREY, HEIGHT, LIVES, RED, WAVE_SECONDS, WHITE, WIDTH, YELLOW
from things import Blast, Rock, Saucer, Ship


class State(Enum):
    PLAYING = auto()
    PAUSED = auto()
    OVER = auto()


class Stars:
    """Three layers of stars that move past."""

    def __init__(self, rng: random.Random):
        self.stars = [(Vector2(rng.randrange(WIDTH), rng.randrange(HEIGHT)), layer) for layer in (1, 2, 3) for _ in range(30)]

    def update(self, dt: float) -> None:
        for pos, layer in self.stars:
            pos.y = (pos.y + layer * 25 * dt) % HEIGHT

    def draw(self, screen: Surface) -> None:
        for pos, layer in self.stars:
            shade = 70 * layer
            screen.fill((shade, shade, min(255, shade + 40)), (int(pos.x), int(pos.y), layer, layer))


class Game:
    def __init__(self, seed: int | None):
        self.rng = random.Random(seed)
        self.font = pygame.font.Font(None, 28)
        self.big_font = pygame.font.Font(None, 64)
        self.sounds = {
            "shot": art.tone(900, 300, 0.12),
            "blast": art.tone(200, 40, 0.35),
            "hit": art.tone(500, 60, 0.6, 0.5),
        }
        self.stars = Stars(self.rng)
        self.log: list[str] = []
        self.best = 0
        self.start()

    def start(self) -> None:
        self.all = pygame.sprite.LayeredUpdates()
        self.rocks = pygame.sprite.Group()
        self.saucers = pygame.sprite.Group()
        self.shots = pygame.sprite.Group()
        self.enemy_shots = pygame.sprite.Group()
        self.ship = Ship(self.all)
        self.score = 0
        self.lives = LIVES
        self.wave = 1
        self.time = 0.0
        self.next_rock = 0.5
        self.next_saucer = 6.0
        self.shooting = False
        self.state = State.PLAYING

    # -- input ---------------------------------------------------------------
    def handle(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.shooting = True
            elif event.key == pygame.K_p and self.state is not State.OVER:
                self.state = State.PLAYING if self.state is State.PAUSED else State.PAUSED
                self.log.append(self.state.name.lower())
            elif event.key == pygame.K_RETURN and self.state is State.OVER:
                self.start()
                self.log.append("new game")
        elif event.type == pygame.KEYUP and event.key == pygame.K_SPACE:
            self.shooting = False

    def steer(self, keys) -> None:
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        self.ship.direction = int(right) - int(left)

    # -- a step --------------------------------------------------------------
    def update(self, dt: float) -> None:
        if self.state is State.PAUSED:
            return
        self.stars.update(dt)
        self.time += dt
        if self.state is State.PLAYING:
            if self.shooting and self.ship.shoot(self.all, self.shots):
                self.sounds["shot"].play()
            self.new_things(dt)
        self.all.update(dt)
        for saucer in self.saucers:
            saucer.aim(self.ship.pos, self.all, self.enemy_shots)
        self.collide()

    def new_things(self, dt: float) -> None:
        if self.time > self.wave * WAVE_SECONDS:
            self.wave += 1
            self.log.append(f"wave {self.wave}")
        self.next_rock -= dt
        if self.next_rock <= 0:
            self.next_rock = self.rng.uniform(0.3, 1.2) / (1 + self.wave * 0.2)
            size = self.rng.choice([12, 18, 26, 34])
            Rock(Vector2(self.rng.randint(20, WIDTH - 20), -40), size, self.rng, self.all, self.rocks)
        self.next_saucer -= dt
        if self.next_saucer <= 0:
            self.next_saucer = self.rng.uniform(4, 8)
            Saucer(self.rng, self.all, self.saucers)
            self.log.append("a saucer appears")

    def collide(self) -> None:
        hits = pygame.sprite.groupcollide(self.rocks, self.shots, True, True, pygame.sprite.collide_mask)
        for rock, shots in hits.items():
            self.score += rock.points * len(shots)
            Blast(rock.rect.center, rock.size, self.all)
            rock.split(self.rng, self.all, self.rocks)
            self.sounds["blast"].play()
        for saucer in pygame.sprite.groupcollide(self.saucers, self.shots, True, True):
            self.score += saucer.points
            Blast(saucer.rect.center, 30, self.all)
            self.log.append(f"saucer shot down, score {self.score}")
        if self.state is State.PLAYING and self.ship.safe <= 0:
            for group in (self.rocks, self.saucers, self.enemy_shots):
                if pygame.sprite.spritecollide(self.ship, group, True, pygame.sprite.collide_mask):
                    self.hurt()
                    break

    def hurt(self) -> None:
        self.lives -= 1
        self.ship.safe = 2.0
        self.sounds["hit"].play()
        Blast(self.ship.rect.center, 40, self.all)
        self.log.append(f"hit, {self.lives} lives left")
        if self.lives == 0:
            self.state = State.OVER
            self.best = max(self.best, self.score)
            self.ship.kill()
            self.log.append(f"game over, score {self.score}")

    # -- the picture ---------------------------------------------------------
    def draw(self, screen: Surface) -> None:
        screen.fill(BLACK)
        self.stars.draw(screen)
        self.all.draw(screen)
        self.write(screen, f"Score {self.score:05d}", WHITE, topleft=(10, 8))
        self.write(screen, f"Wave {self.wave}", GREY, midtop=(WIDTH // 2, 8))
        for i in range(self.lives):
            pygame.draw.rect(screen, GREEN if self.lives > 1 else RED, (WIDTH - 24 - i * 20, 10, 14, 14), border_radius=4)
        if self.state is not State.PLAYING:
            shade = Surface(screen.get_size(), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 140))
            screen.blit(shade, (0, 0))
            title = "Paused" if self.state is State.PAUSED else "Game over"
            text = self.big_font.render(title, True, YELLOW)
            screen.blit(text, text.get_rect(center=screen.get_rect().center))
            if self.state is State.OVER:
                self.write(screen, f"Best {self.best}. ENTER plays again.", WHITE, center=(WIDTH // 2, HEIGHT // 2 + 50))

    def write(self, screen: Surface, text: str, color, **place) -> None:
        picture = self.font.render(text, True, color)
        screen.blit(picture, picture.get_rect(**place))

    # -- for the demo --------------------------------------------------------
    def take_log(self) -> list[str]:
        lines, self.log = self.log, []
        return lines

    def summary(self) -> str:
        x, y = self.ship.rect.center
        return (f"score {self.score}, wave {self.wave}, lives {self.lives}, ship {x},{y}, rocks {len(self.rocks)}, "
                f"shots {len(self.shots)}+{len(self.enemy_shots)}, sprites {len(self.all)}")
