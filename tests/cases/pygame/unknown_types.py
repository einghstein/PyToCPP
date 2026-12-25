"""Values of unknown type: every class reached by name while the program runs."""
import pygame


def call(thing, name, *args, **kwargs):
    try:
        return getattr(thing, name)(*args, **kwargs)
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def look(thing, *names):
    return [getattr(thing, n) for n in names]


pygame.init()
screen = pygame.display.set_mode((60, 40))
things = {
    "surface": pygame.Surface((8, 6), pygame.SRCALPHA),
    "rect": pygame.Rect(1, 2, 3, 4),
    "vector": pygame.Vector2(3, 4),
    "color": pygame.Color("orange"),
    "font": pygame.font.Font(None, 20),
    "mask": pygame.mask.Mask((5, 5), fill=True),
    "clock": pygame.time.Clock(),
    "group": pygame.sprite.Group(),
    "sound": pygame.mixer.Sound(buffer=bytes(400)),
    "channel": pygame.mixer.Channel(1),
}
s = things["surface"]
print(call(s, "fill", "red"), call(s, "fill", (1, 2, 3), rect=(0, 0, 2, 2)), call(s, "get_at", (1, 1)), call(s, "get_rect", center=(9, 9)))
print(call(s, "blit", s, (3, 3)), call(s, "nope"), call(s, "get_at", (100, 0)), call(s, "convert_alpha"))
print(call(s, "subsurface", (1, 1, 2, 2)), call(s, "copy"), call(s, "set_alpha", 90), call(s, "get_alpha"), call(s, "get_size"))
r = things["rect"]
print(look(r, "x", "center", "size", "bottomright"), call(r, "move", 3, 3), call(r, "colliderect", (0, 0, 9, 9)), call(r, "inflate", 2, 2))
r.x += 7
r.center = (20, 20)
print(r, call(r, "collidepoint", 20, 20), call(r, "clamp", (0, 0, 5, 5)), r[0], list(r))
v = things["vector"]
v.x *= 2
v += (1, 1)
print(v, look(v, "x", "y"), call(v, "length"), call(v, "normalize"), v * 2, -v, v.xy, call(v, "distance_to", (0, 0)))
c = things["color"]
c.a = 9
print(c, look(c, "r", "g", "hsva"), call(c, "lerp", "black", 0.5), c == pygame.Color(255, 165, 0, 9), c[1])
f = things["font"]
print(call(f, "size", "abc"), call(f, "render", "abc", True, "red"), call(f, "get_height"))
m = things["mask"]
print(m, call(m, "count"), call(m, "overlap", m, (2, 2)), call(m, "get_at", (1, 1)), call(m, "scale", (2, 2)), call(m, "get_at", (9, 9)))
g = things["group"]
sprite = pygame.sprite.Sprite()
sprite.image = s
sprite.rect = r
print(call(g, "add", sprite), len(g), call(g, "has", sprite), call(g, "draw", screen), call(sprite, "groups") == [g], call(sprite, "kill"), g)
print(call(things["clock"], "tick", 1000) >= 0, call(things["sound"], "get_length") > 0, call(things["sound"], "set_volume", 0.25),
      call(things["sound"], "get_volume"), call(things["channel"], "get_busy"))
events = [pygame.event.Event(pygame.USEREVENT, name="a", at=(1, 2)), pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a)]
for e in events:
    print(look(e, "type", "dict"), hasattr(e, "key"), getattr(e, "name", None))
print([type(t).__name__ for t in things.values()])
