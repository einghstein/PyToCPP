"""pygame.mixer without a sound card: channels, volumes, events, music."""
import math
import os
import struct
import tempfile

import pygame
from pygame.mixer import music


def write(path: str, seconds: float, tone: float) -> None:
    rate = 22050
    samples = b"".join(struct.pack("<h", int(9000 * math.sin(i * tone / rate * math.tau))) for i in range(int(rate * seconds)))
    with open(path, "wb") as f:
        f.write(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(samples), b"WAVE", b"fmt ", 16, 1, 1, rate, rate * 2, 2, 16,
                            b"data", len(samples)))
        f.write(samples)


folder = tempfile.mkdtemp()
beep, tune = os.path.join(folder, "beep.wav"), os.path.join(folder, "tune.wav")
write(beep, 0.15, 440)
write(tune, 1.5, 220)
pygame.mixer.pre_init(44100, -16, 2, 512)
pygame.init()
pygame.display.set_mode((20, 20))
DONE = pygame.event.custom_type()
print(pygame.mixer.get_init(), pygame.mixer.get_num_channels(), pygame.mixer.get_busy(), DONE == pygame.USEREVENT + 1)


def events() -> list[int]:
    return [e.type - pygame.USEREVENT for e in pygame.event.get() if e.type >= pygame.USEREVENT]


sound = pygame.mixer.Sound(beep)
print(round(sound.get_length(), 2), sound.get_volume(), sound.get_num_channels(), len(sound.get_raw()))
sound.set_volume(0.5)
print(sound.get_volume())
channel = sound.play()
channel.set_endevent(DONE)
print(channel.get_busy(), channel.get_sound() is sound, sound.get_num_channels(), pygame.mixer.get_busy())
pygame.time.wait(400)
print(channel.get_busy(), pygame.mixer.get_busy(), events())
other = pygame.mixer.Sound(file=tune)
channel = pygame.mixer.Channel(3)
channel.play(other, loops=-1)
channel.set_volume(0.25)
channel.queue(sound)
print(channel.get_volume(), channel.get_queue() is sound, pygame.mixer.find_channel() is not None)
channel.pause()
print(channel.get_busy())
channel.unpause()
channel.stop()
print(channel.get_busy(), other.get_num_channels())
pygame.mixer.set_num_channels(2)
print([sound.play() is not None for _ in range(3)], pygame.mixer.find_channel(), pygame.mixer.find_channel(True) is not None)
pygame.mixer.stop()

music.load(tune)
music.set_volume(0.75)
music.set_endevent(DONE)
music.play()
pygame.time.wait(100)
print(music.get_busy(), music.get_volume(), 20 < music.get_pos() < 1000)
music.pause()
print(music.get_busy())
music.unpause()
music.stop()
print(music.get_busy(), music.get_pos(), events())
music.load(beep)
music.play()
pygame.time.wait(500)
print(music.get_busy(), events())
for name, test in {
    "missing": lambda: pygame.mixer.Sound("/nowhere/a.wav"), "music": lambda: music.load("/nowhere/a.ogg"),
    "channel": lambda: pygame.mixer.Channel(70),
}.items():
    try:
        print(name, test())
    except (OSError, IndexError, pygame.error) as e:
        print(name, type(e).__name__, e)
pygame.mixer.quit()
print(pygame.mixer.get_init())
try:
    pygame.mixer.Sound(beep)
except pygame.error as e:
    print(e)
