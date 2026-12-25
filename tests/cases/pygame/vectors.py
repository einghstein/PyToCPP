"""pygame.Vector2 and Vector3."""
import math
import random
import pygame
from pygame import Vector2, Vector3
from pygame.math import Vector2 as Vec


class Ball:
    def __init__(self, pos, vel):
        self.pos = Vec(pos)
        self.vel = pygame.math.Vector2(vel)
        self.home = self.pos

    def step(self, dt):
        self.pos += self.vel * dt
        if not 0 <= self.pos.x <= 100:
            self.vel.x *= -1
        self.vel.y += 9.81 * dt


def attempt(name, f):
    try:
        print(name, f())
    except (TypeError, ValueError, IndexError, AttributeError, ZeroDivisionError) as e:
        print(name, type(e).__name__, e)


ball = Ball((10, 20), (3, -4))
for _ in range(50):
    ball.step(0.1)
print(ball.pos, ball.vel, ball.home is ball.pos, ball.home == ball.pos)
v, w = Vector2(3, 4), Vector2(1.5, -2)
print(v, repr(v), v + w, v - w, v * 2, 3 * v, v * w, v / 2, v // 2, -v, +v, v + (1, 2), (1, 2) + v, [5, 5] - v, v * (1, 2))
print(v.length(), v.magnitude(), v.length_squared(), v.normalize(), v.distance_to(w), v.distance_to((0, 0)), v.dot(w), v.cross(w))
print(v.rotate(90), v.rotate(30), v.angle_to(w), v.as_polar(), v.lerp((10, 10), 0.5), v.reflect((0, 1)), v.project((1, 1)))
print(v.move_towards((10, 10), 2), v.slerp((4, 3), 0.5), v.clamp_magnitude(2), v.clamp_magnitude(6, 8), Vector2.from_polar((2, 90)))
print(v == (3, 4), v == [3, 4], v == w, v != w, v == (3, 4.00000001), bool(Vector2()), bool(v), 3 in v, len(v), v[0], v[-1], list(v), tuple(v))
x, y = v
print(x, y, v.xy, v.yx, v.xx, v.elementwise() * w, v.elementwise() ** 2, 1 / v.elementwise(), abs(-w.elementwise()))
u = v
u += w
print(u is v, v)
u -= (1, 1); u *= 2; u /= 4
print(u is v, v, u.copy() is u)
u.x = 5; u.y -= 1; u[0] += 2; u.xy = (u.y, u.x)
print(u, v, round(Vector2(1.55, 2.449), 1), round(v))
u.update(7, 8); u.normalize_ip(); print(u, u.is_normalized())
u.scale_to_length(3); u.rotate_ip(45); u.update((1, 2)); u.reflect_ip((1, 0)); u.move_towards_ip((9, 9), 3); print(u)
u.update(); print(u, Vector2(5), Vector2([1, 2]), Vector2(u), Vector2(1 / 3, -0.0))
a, b = Vector3(1, 2, 3), Vector3((3, 2, 1))
print(a, repr(a), a + b, a * 2, a * b, a.cross(b), a.length(), a.rotate(30, (0, 1, 0)), a.rotate_x(30), a.angle_to(b), a.as_spherical(), a.xy, a == (1, 2, 3))
a.z += 1.5; a.rotate_z_ip(90); print(a, a.x, Vector3.from_spherical((1, 30, 60)), a.normalize(), list(a))
print(pygame.math.lerp(1, 3, 0.5), pygame.math.clamp(5, 1, 3), pygame.math.clamp(2.5, 1, 3), math.hypot(*v), sum(v), max(v))
z = Vector2()
for name, f in {"norm": lambda: z.normalize(), "make": lambda: Vector2("a"), "three": lambda: Vector2((1, 2, 3)), "add": lambda: v + 1,
                "div": lambda: v / 0, "index": lambda: v[2], "hash": lambda: hash(v), "less": lambda: v < v, "lerp": lambda: v.lerp((1, 1), 2),
                "attr": lambda: getattr(v, "foo"), "scale": lambda: z.scale_to_length(1), "reflect": lambda: v.reflect(z), "dot": lambda: v.dot(5)}.items():
    attempt(name, f)
mixed = [Vector2(1, 2), 5, "x"]
m = mixed[0]
print(m, m.x, m.length(), m + (1, 1), m * 2, 2 * m, m.rotate(90), m.yx, m == (1, 2), m[1], list(m), m - m, m / 2)
n = m
n += (5, 5)
n.x = 9
n.normalize_ip()
print(m is n, m, mixed[0])
rng = random.Random(11)
total = 0
for _ in range(3000):
    p, q = (Vector2(rng.uniform(-9, 9), rng.uniform(-9, 9)) for _ in range(2))
    t = rng.random()
    parts = [p.rotate(t * 720 - 360), p.slerp(q, t), p.slerp(q, -t), p.reflect(q), p.project(q), p.angle_to(q), p.move_towards(q, t * 5), p.as_polar(),
             p.clamp_magnitude(t * 9), p // t, p / t, p.lerp(q, t), p.normalize(), p.elementwise() % q, p.elementwise() // q, p.cross(q)]
    d = Vector3(p.x, p.y, t)
    e = Vector3(q.y, t, q.x)
    parts += [d.rotate(t * 500, e), d.slerp(e, t), d.cross(e), d.angle_to(e), d.as_spherical(), d.rotate_y(t * 99), d.project(e), d.reflect(e)]
    total = (total * 31 + sum(ord(ch) * i for i, ch in enumerate(repr(parts), 1))) % 1000000007
print(total)
