"""Señales sintéticas SOLO para pruebas de software. El producto no importa nunca este módulo.

Los resultados obtenidos aquí comprueban el código, no la capacidad real de detección.
"""

from __future__ import annotations

import random

from wavevision.acquisition.stream import ReceiverStream


def samples(kind, seconds=30, refresh=3.0, poll=1.0, seed=0, level=-55, freq=5180, receiver="xiaomi", t0=0.0, spread=None):
    """Señal con refresco físico `refresh` consultada cada `poll` segundos."""
    rng = random.Random(seed)
    sigma = spread if spread is not None else {"reposo": 0.35, "movimiento": 3.0}[kind]
    stream = ReceiverStream(receiver, poll)
    value, next_update, t = level, t0, t0
    while t < t0 + seconds:
        if t >= next_update - 1e-9:
            value = round(level + rng.gauss(0, sigma))
            next_update += refresh
        stream.add({"rssi": value, "freq": freq, "link_mbps": 433, "connected": True}, t, 1e9 + t, "test", 5.0)
        t = round(t + poll, 6)
    return list(stream.samples)
