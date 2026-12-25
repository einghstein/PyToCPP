"""A small game with sprites and groups."""
import pygame


class Ball(pygame.sprite.Sprite):
    def __init__(self, x: int, y: int, color: str, *groups):
        super().__init__(*groups)
        self.image = pygame.Surface((10, 10))
        self.image.fill(color)
        self.rect = self.image.get_rect(topleft=(x, y))
        self.speed = 3

    def update(self):
        self.rect.x += self.speed
        if self.rect.right > 64:
            self.kill()


class Wall(pygame.sprite.Sprite):
    def __init__(self, x: int):
        pygame.sprite.Sprite.__init__(self)
        self.image = pygame.Surface((4, 40))
        self.image.fill("white")
        self.rect = self.image.get_rect()
        self.rect.topleft = (x, 5)


pygame.init()
screen = pygame.display.set_mode((64, 48))
balls = pygame.sprite.Group()
walls = pygame.sprite.Group(Wall(50))
for i in range(4):
    balls.add(Ball(i * 12, i * 9, ("red", "blue", "green", "yellow")[i]))
everything = pygame.sprite.Group(balls, walls)
for step in range(12):
    balls.update()
    screen.fill((0, 0, 30))
    everything.draw(screen)
    hit = pygame.sprite.groupcollide(balls, walls, step > 8, False)
    print(step, len(balls), len(everything), len(hit), [s.rect for s in balls], [screen.get_at((x, 20)) for x in range(0, 60, 13)])
for ball in balls:
    print(ball, ball.speed, ball.alive(), pygame.sprite.spritecollideany(ball, walls))
pygame.quit()
