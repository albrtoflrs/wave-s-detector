"""Escaneo RoomPlan sintético SOLO para pruebas: imita la forma del formato, no un archivo real."""

from __future__ import annotations

import math


def make(outline, doors=(), windows=(), objects=(), turn=0.0, shift=(0.0, 0.0), height=2.4, base=-1.3, floor=True):
    """outline, puertas y muebles en coordenadas de plano; el escaneo sale girado y desplazado."""
    c, s = math.cos(turn), math.sin(turn)

    def matrix(x, y, up, angle):
        a = angle + turn
        px, py = x * c - y * s + shift[0], x * s + y * c + shift[1]
        ca, sa = math.cos(a), math.sin(a)
        return [ca, 0, sa, 0, 0, 1, 0, 0, -sa, 0, ca, 0, px, up, py, 1]

    def piece(category, x, y, z, angle, size, confidence="high"):
        return {"category": {category: {}}, "confidence": {confidence: {}}, "dimensions": list(size),
                "transform": matrix(x, y, base + z + size[1] / 2, angle), "identifier": f"{category}-{x}-{y}", "polygonCorners": []}

    walls = []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        walls.append(piece("wall", (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0, math.atan2(b[1] - a[1], b[0] - a[0]), (math.dist(a, b), height, 0)))
    out = {"version": 2, "walls": walls, "openings": [], "floors": [],
           "doors": [piece("door", x, y, 0, a, (0.8, 2.0, 0)) for x, y, a in doors],
           "windows": [piece("window", x, y, 1.0, a, (1.2, 1.1, 0)) for x, y, a in windows],
           "objects": [piece(k, x, y, 0, a, size, conf) for k, x, y, a, size, conf in objects]}
    if floor:
        # Suelo: el plano local XY está tumbado, con la normal hacia arriba.
        flat = [c, 0, s, 0, -s, 0, c, 0, 0, -1, 0, 0, shift[0], base, shift[1], 1]
        out["floors"] = [{"category": {"floor": {}}, "confidence": {"high": {}}, "dimensions": [4, 5, 0], "transform": flat,
                          "polygonCorners": [[x, y, 0] for x, y in outline]}]
    return out


def make_lines(outline, doors=(), openings=(), windows=(), turn=0.0, shift=(0.0, 0.0), height=2.5, unit="m", centers=True):
    """Plano por líneas. Los huecos se dan como (índice de pared, distancia al centro, ancho, alto, umbral)."""
    c, s, k = math.cos(turn), math.sin(turn), {"m": 1.0, "ft": 0.3048}[unit]

    def point(p):
        return {"id": "p", "x": (p[0] * c - p[1] * s + shift[0]) / k, "y": (p[0] * s + p[1] * c + shift[1]) / k}

    sides = list(zip(outline, outline[1:] + outline[:1]))
    walls = [{"id": f"w{i}", "startPoint": point(a), "endPoint": point(b), "height": height / k, "length": math.dist(a, b) / k, "thickness": None}
             for i, (a, b) in enumerate(sides)]

    def gaps(items):
        out = []
        for i, along, width, tall, sill in items:
            a, b = sides[i]
            t = along / math.dist(a, b)
            gap = {"id": "g", "wallID": f"w{i}", "offsetFromWallStart": along / k, "width": width / k, "height": tall / k, "sillHeight": sill / k}
            if centers:
                gap["centerPoint"] = point((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            out.append(gap)
        return out

    room = {"kind": "room", "walls": walls, "doors": gaps(doors), "openings": gaps(openings), "windows": gaps(windows),
            "floorPolygon": {"points": [point(p) for p in outline]}}
    return {"schemaVersion": 1, "units": {"length": unit}, "rooms": [room], "wallPhotos": [{"jpeg": "x" * 5000}]}
