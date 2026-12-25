"""Events, keys, the mouse, the clock and the window."""
import pygame
from pygame.locals import *

pygame.init()
screen = pygame.display.set_mode((120, 90))
pygame.display.set_caption("Events")
print(pygame.display.get_caption(), screen.get_size(), pygame.display.get_surface() is screen, pygame.display.get_init())
pygame.event.get()
SPAWN = pygame.event.custom_type()
pygame.event.post(pygame.event.Event(KEYDOWN, key=K_LEFT, mod=KMOD_SHIFT, unicode="", scancode=80))
pygame.event.post(pygame.event.Event(KEYDOWN, {"key": K_a, "mod": 0, "unicode": "a"}))
pygame.event.post(pygame.event.Event(MOUSEBUTTONDOWN, pos=(30, 40), button=1))
pygame.event.post(pygame.event.Event(MOUSEMOTION, pos=(31, 42), rel=(1, 2), buttons=(1, 0, 0)))
pygame.event.post(pygame.event.Event(SPAWN, kind="bat", level=3))
pygame.event.post(pygame.event.Event(QUIT))
print(pygame.event.peek(QUIT), pygame.event.peek([KEYUP, SPAWN]), pygame.event.peek(KEYUP))
target = pygame.Rect(20, 20, 30, 30)
running = True
while running:
    for event in pygame.event.get():
        if event.type == QUIT:
            print("quit", event)
            running = False
        elif event.type == KEYDOWN:
            if event.key == K_LEFT and event.mod & KMOD_SHIFT:
                print("left with shift", pygame.key.name(event.key))
            else:
                print("key", repr(event.unicode), pygame.key.name(event.key), event)
        elif event.type == MOUSEBUTTONDOWN and event.button == 1:
            print("click", event.pos, target.collidepoint(event.pos))
        elif event.type == MOUSEMOTION:
            x, y = event.pos
            print("move", x + y, event.rel, event.buttons[0])
        elif event.type == SPAWN:
            print("spawn", event.kind, event.level * 2, event.dict, pygame.event.event_name(event.type))
print(pygame.event.poll(), len(pygame.event.get()))

pygame.event.set_blocked(MOUSEMOTION)
print(pygame.event.get_blocked(MOUSEMOTION), pygame.event.post(pygame.event.Event(MOUSEMOTION, pos=(1, 1))))
pygame.event.set_allowed(None)
for n in range(3):
    pygame.event.post(pygame.event.Event(USEREVENT, n=n))
pygame.event.post(pygame.event.Event(KEYUP, key=K_UP))
print([e.n for e in pygame.event.get(USEREVENT)], [e.key == K_UP for e in pygame.event.get(exclude=USEREVENT)])
pygame.event.post(pygame.event.Event(USEREVENT, n=9))
pygame.event.clear()
print(pygame.event.get(), pygame.event.Event(USEREVENT, a=1) == pygame.event.Event(USEREVENT, a=1))

keys = pygame.key.get_pressed()
print(keys[K_LEFT], keys[K_SPACE] or keys[K_w], any(keys[k] for k in (K_a, K_d)), pygame.key.get_mods())
print([pygame.key.name(k) for k in (K_RETURN, K_ESCAPE, K_F1, K_KP5, K_SPACE)], pygame.key.key_code("up") == K_UP)
print(pygame.mouse.get_pressed(), pygame.mouse.get_visible(), pygame.mouse.set_visible(False), pygame.mouse.get_visible())

clock = pygame.time.Clock()
total = sum(clock.tick(50) for _ in range(12))
print(200 <= total <= 400, 25 < clock.get_fps() < 60, clock.get_time() >= 15, pygame.time.get_ticks() > 200)
pygame.time.set_timer(SPAWN, 20, 3)
pygame.time.wait(200)
print(len(pygame.event.get(SPAWN)))
print(pygame.event.wait(10))
for name, test in {
    "attribute": lambda: pygame.event.Event(USEREVENT, a=1).b, "type": lambda: pygame.event.Event(-5),
    "code": lambda: pygame.key.key_code("nokey"), "size": lambda: pygame.display.set_mode((-3, 4)),
}.items():
    try:
        print(name, test())
    except (ValueError, AttributeError, pygame.error) as e:
        print(name, type(e).__name__, e)
pygame.quit()
print(pygame.get_init(), pygame.display.get_init())
try:
    pygame.event.get()
except pygame.error as e:
    print(e)
