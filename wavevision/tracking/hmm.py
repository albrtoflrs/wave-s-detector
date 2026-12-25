"""Suavizado temporal de zonas mediante el filtro hacia delante de un modelo oculto de Markov.

No inventa trayectorias: solo reparte la incertidumbre entre zonas que el clasificador ya distingue.
"""

from __future__ import annotations


class ZoneFilter:
    def __init__(self, zones: list[str], stay: float = 0.85, adjacency: dict | None = None):
        self.zones = list(zones)
        self.stay = stay
        self.adjacency = adjacency or {}
        self.belief: dict | None = None

    def reset(self) -> None:
        self.belief = None

    def _moves(self, zone):
        near = [z for z in self.adjacency.get(zone, self.zones) if z in self.zones and z != zone]
        return near or [z for z in self.zones if z != zone]

    def step(self, likelihood: dict) -> dict:
        if self.belief is None:
            prior = {z: 1 / len(self.zones) for z in self.zones}
        else:
            prior = dict.fromkeys(self.zones, 0.0)
            for zone, p in self.belief.items():
                moves = self._moves(zone)
                prior[zone] += p * (self.stay if moves else 1.0)
                for other in moves:
                    prior[other] += p * (1 - self.stay) / len(moves)
        post = {z: prior[z] * max(1e-6, likelihood.get(z, 0.0)) for z in self.zones}
        total = sum(post.values())
        self.belief = {z: v / total for z, v in post.items()}
        return self.belief
