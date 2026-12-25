"""Starfall, a small space shooter made with pygame.

    python3 examples/starfall/main.py
    python3 -m pytocpp examples/starfall/main.py --run

Arrow keys or A and D move the ship, SPACE shoots, P pauses, ESC leaves.
``--demo FRAMES`` plays by itself without a window and prints what happened;
``--shot FILE`` saves the last picture of the demo.
"""
import argparse
import os
import zlib

import pygame

from game import Game
from pilot import Pilot
from settings import FPS, HEIGHT, TITLE, WIDTH


def play() -> None:
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()
    game = Game(seed=None)
    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            else:
                game.handle(event)
        game.steer(pygame.key.get_pressed())
        game.update(dt)
        game.draw(screen)
        pygame.display.flip()
    pygame.quit()


def demo(frames: int, seed: int, shot: str | None) -> None:
    """The same game, played by a program: always the same for the same seed."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    game = Game(seed)
    pilot = Pilot(game)
    for frame in range(1, frames + 1):
        for event in pilot.events():
            pygame.event.post(event)
        for event in pygame.event.get():
            game.handle(event)
        game.ship.direction = pilot.direction()
        game.update(1 / FPS)
        game.draw(screen)
        for line in game.take_log():
            print(f"{frame:5} {line}")
        if frame % 100 == 0:
            picture = zlib.crc32(pygame.image.tobytes(screen, "RGB"))
            print(f"{frame:5} {game.summary()}  picture {picture:08x}")
    if shot:
        pygame.image.save(screen, shot)
    pygame.quit()


def main() -> None:
    parser = argparse.ArgumentParser(description="A small space shooter.")
    parser.add_argument("--demo", type=int, metavar="FRAMES", help="play by itself, without a window")
    parser.add_argument("--seed", type=int, default=7, help="another demo (default: 7)")
    parser.add_argument("--shot", metavar="FILE", help="save the last picture of the demo")
    args = parser.parse_args()
    if args.demo is not None:
        demo(args.demo, args.seed, args.shot)
    else:
        play()


if __name__ == "__main__":
    main()
