from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

G = 1.0


@dataclass
class Body:
    name: str
    mass: float
    position: NDArray[np.float64]
    velocity: np.ndarray

    def momentum(self) -> np.ndarray:
        return self.mass * self.velocity


class System:
    def __init__(self, bodies: list[Body]) -> None:
        self.bodies = bodies
        self.x = np.array([b.position for b in bodies])
        self.v = np.array([b.velocity for b in bodies])
        self.m = np.array([b.mass for b in bodies])
        self.time = 0.0

    def accelerations(self) -> np.ndarray:
        d = self.x[np.newaxis, :, :] - self.x[:, np.newaxis, :]
        r2 = (d ** 2).sum(axis=2) + 1e-3
        np.fill_diagonal(r2, 1.0)
        return G * (d * (self.m / r2 ** 1.5)[:, :, None]).sum(axis=1)

    def step(self, dt: float) -> None:
        a = self.accelerations()
        self.v += a * dt / 2
        self.x += self.v * dt
        self.v += self.accelerations() * dt / 2
        self.time += dt

    @property
    def energy(self) -> float:
        kinetic = 0.5 * np.sum(self.m * np.sum(self.v ** 2, axis=1))
        potential = 0.0
        for i in range(len(self.m)):
            for j in range(i + 1, len(self.m)):
                r = np.linalg.norm(self.x[i] - self.x[j])
                potential -= G * self.m[i] * self.m[j] / r
        return kinetic + potential
