"""Sizes, colors and numbers of the game."""
from pygame import Color

TITLE = "Starfall"
WIDTH, HEIGHT = 480, 640
FPS = 60

BLACK = Color(8, 8, 20)
WHITE = Color("white")
YELLOW = Color(255, 220, 90)
RED = Color(235, 70, 60)
GREEN = Color("#5ad47c")
BLUE = Color(90, 160, 255)
GREY = Color("grey60")

SHIP_SPEED = 300.0
SHOT_SPEED = -520.0
RELOAD = 0.22
LIVES = 3
WAVE_SECONDS = 12.0
