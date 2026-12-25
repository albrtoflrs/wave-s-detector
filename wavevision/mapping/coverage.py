"""Mapa de cobertura por recorrido. Distingue siempre lo medido de lo interpolado.

Describe cómo llega la señal a cada punto donde se colocó el teléfono. No localiza personas.
"""

from __future__ import annotations

import math

from ..signal.dsp import mean, median, std

CELLS = (0.5, 0.75, 1.0)
MAX_REACH = 1.5  # metros: más lejos de un punto medido no se rellena nada


def point_stats(samples) -> dict | None:
    x = [s.rssi for s in samples if s.usable]
    if len(x) < 4:
        return None
    changes = sum(a != b for a, b in zip(x, x[1:]))
    links = [s.link_mbps for s in samples if s.usable and s.link_mbps]
    return {"rssi": round(median(x), 1), "noise": round(std(x), 2), "n": len(x), "changes": changes,
            "link_mbps": round(mean(links)) if links else None}


def inside(poly, x, y) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def coverage(room: dict, points: list[dict], cell: float, band=None) -> dict:
    """Rejilla con valores medidos e interpolados por distancia inversa."""
    points = [p for p in points if band is None or p["band"] == band]
    measured: dict = {}
    cols, rows = math.ceil(room["width"] / cell), math.ceil(room["length"] / cell)
    for p in points:
        key = (min(cols - 1, int(p["x"] / cell)), min(rows - 1, int(p["y"] / cell)))
        measured.setdefault(key, []).append(p["stats"])
    out = []
    for i in range(cols):
        for j in range(rows):
            x, y = (i + 0.5) * cell, (j + 0.5) * cell
            if not inside(room["floor"], x, y):
                continue
            if (i, j) in measured:
                stats = measured[i, j]
                out.append({"i": i, "j": j, "x": x, "y": y, "measured": True, "n": sum(s["n"] for s in stats),
                            "rssi": round(mean([s["rssi"] for s in stats]), 1),
                            "noise": round(mean([s["noise"] for s in stats]), 2)})
                continue
            near = [(math.dist((x, y), (p["x"], p["y"])), p["stats"]) for p in points]
            near = [(d, s) for d, s in near if d <= MAX_REACH]
            if len(near) < 2:
                out.append({"i": i, "j": j, "x": x, "y": y, "measured": False, "rssi": None, "noise": None})
                continue
            weights = [1 / max(d, 0.1) ** 2 for d, _ in near]
            total = sum(weights)
            out.append({"i": i, "j": j, "x": x, "y": y, "measured": False,
                        "rssi": round(sum(w * s["rssi"] for w, (_, s) in zip(weights, near)) / total, 1),
                        "noise": round(sum(w * s["noise"] for w, (_, s) in zip(weights, near)) / total, 2)})
    return {"cell": cell, "cells": out, "measured": sum(c["measured"] for c in out), "total": len(out),
            "note": "Señal recibida al colocar el teléfono en cada punto. No indica dónde hay personas."}
