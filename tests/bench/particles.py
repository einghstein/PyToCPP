class Vec:
    def __init__(self, x: float, y: float) -> None:
        self.x = x
        self.y = y

    def __add__(self, other: "Vec") -> "Vec":
        return Vec(self.x + other.x, self.y + other.y)

    def scale(self, k: float) -> "Vec":
        return Vec(self.x * k, self.y * k)


class Particle:
    def __init__(self, pos: Vec, vel: Vec) -> None:
        self.pos = pos
        self.vel = vel
        self.bounces = 0

    def step(self, dt: float, gravity: Vec) -> None:
        self.vel = self.vel + gravity.scale(dt)
        self.pos = self.pos + self.vel.scale(dt)
        if self.pos.y < 0.0:
            self.pos.y = -self.pos.y
            self.vel.y = -self.vel.y * self.damping()
            self.bounces += 1
        if self.pos.x < 0.0 or self.pos.x > 100.0:
            self.vel.x = -self.vel.x
            self.bounces += 1

    def damping(self) -> float:
        return 0.9

    def energy(self) -> float:
        return 0.5 * (self.vel.x ** 2 + self.vel.y ** 2) + 9.81 * self.pos.y


class Bouncy(Particle):
    def damping(self) -> float:
        return 0.99


def make(count: int) -> list[Particle]:
    out: list[Particle] = []
    for i in range(count):
        cls = Bouncy if i % 3 == 0 else Particle
        out.append(cls(Vec(i % 100 * 1.0, 10.0 + i % 37), Vec((i % 11) - 5.0, (i % 7) * 1.0)))
    return out


particles = make(1000)
gravity = Vec(0.0, -9.81)
for frame in range(2200):
    for p in particles:
        p.step(0.01, gravity)
    if frame % 100 == 0:
        print(frame, f"{sum(p.energy() for p in particles):.4f}")
print(sum(p.bounces for p in particles))
print(f"{max(p.pos.y for p in particles):.6f}")
