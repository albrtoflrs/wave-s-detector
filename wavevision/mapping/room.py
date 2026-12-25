"""Modelo de habitación editable. Coordenadas en metros: x a lo ancho, y a lo largo, z en altura."""

from __future__ import annotations

import math

KINDS = {
    # tipo: (nombre, ancho, fondo, alto, elevación)
    "router": ("Router MR70X", 0.26, 0.15, 0.05, 1.0),
    "xiaomi": ("Xiaomi", 0.08, 0.03, 0.16, 1.0),
    "puerta": ("Puerta", 0.8, 0.06, 2.03, 0.0),
    "ventana": ("Ventana", 1.2, 0.06, 1.1, 1.0),
    "columna": ("Columna", 0.3, 0.3, 2.5, 0.0),
    "cama": ("Cama", 1.4, 1.95, 0.5, 0.0),
    "armario": ("Armario", 1.2, 0.6, 2.1, 0.0),
    "escritorio": ("Escritorio", 1.2, 0.6, 0.75, 0.0),
    "silla": ("Silla", 0.45, 0.45, 0.9, 0.0),
    "mesa": ("Mesa", 0.9, 0.9, 0.75, 0.0),
    "mueble": ("Otro mueble", 0.8, 0.4, 1.0, 0.0),
}
MAX_OBJECTS = 80


class RoomError(ValueError):
    pass


def _obj(oid, kind, x, y, rot=0, name=None, **extra):
    label, w, d, h, z = KINDS[kind]
    return {"id": oid, "kind": kind, "name": name or label, "x": x, "y": y, "z": z, "rot": rot,
            "w": w, "d": d, "h": h, **extra}


def default_room() -> dict:
    """Distribución provisional. Las medidas y la puerta 2 están pendientes de ajuste por el usuario."""
    return {
        "name": "Mi habitación", "width": 4.0, "length": 5.0, "height": 2.5,
        "floor": [[0, 0], [4, 0], [4, 5], [0, 5]],
        "objects": [
            _obj("router", "router", 2.0, 0.25),
            _obj("xiaomi", "xiaomi", 2.0, 4.8, 180),
            _obj("puerta_1", "puerta", 0.8, 0.0, name="Puerta 1"),
            _obj("puerta_2", "puerta", 4.0, 3.9, 90, name="Puerta 2"),
            _obj("puerta_3", "puerta", 1.0, 5.0, name="Puerta 3"),
        ],
        "zones": [
            {"id": "puerta_1", "name": "Puerta 1", "x": 0.8, "y": 0.8, "r": 0.8},
            {"id": "puerta_2", "name": "Puerta 2", "x": 3.2, "y": 3.9, "r": 0.8},
            {"id": "puerta_3", "name": "Puerta 3", "x": 1.0, "y": 4.2, "r": 0.8},
            {"id": "centro", "name": "Centro", "x": 2.0, "y": 2.4, "r": 0.9},
        ],
        "provisional": True,
    }


def _num(value, low, high, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise RoomError(f"{what} debe estar entre {low} y {high}")
    return round(float(value), 3)


def _text(value, what, limit=40):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise RoomError(f"{what} no es válido")
    return value.strip()


def validate(room) -> dict:
    """Normaliza una habitación importada: descarta claves desconocidas y rechaza valores imposibles."""
    if not isinstance(room, dict):
        raise RoomError("El archivo no contiene una habitación")
    out = {
        "name": _text(room.get("name", "Mi habitación"), "El nombre"),
        "width": _num(room.get("width"), 1, 20, "El ancho"),
        "length": _num(room.get("length"), 1, 20, "El largo"),
        "height": _num(room.get("height"), 1.8, 6, "La altura"),
        "provisional": bool(room.get("provisional", False)),
    }
    floor = room.get("floor")
    if not isinstance(floor, list) or not 3 <= len(floor) <= 24:
        raise RoomError("La forma del suelo necesita entre 3 y 24 esquinas")
    try:
        out["floor"] = [[_num(x, 0, 20, "La esquina"), _num(y, 0, 20, "La esquina")] for x, y in floor]
    except (TypeError, ValueError) as exc:
        raise exc if isinstance(exc, RoomError) else RoomError("La forma del suelo no es válida") from exc
    if abs(_area(out["floor"])) < 0.5:
        raise RoomError("La superficie del suelo es demasiado pequeña")
    objects, seen = [], set()
    items = room.get("objects")
    if not isinstance(items, list) or len(items) > MAX_OBJECTS:
        raise RoomError("La lista de objetos no es válida")
    for item in items:
        if not isinstance(item, dict) or item.get("kind") not in KINDS:
            raise RoomError("Hay un objeto de tipo desconocido")
        oid = _text(item.get("id"), "El identificador del objeto")
        if oid in seen:
            raise RoomError("Hay objetos con el identificador repetido")
        seen.add(oid)
        objects.append({
            "id": oid, "kind": item["kind"], "name": _text(item.get("name"), "El nombre del objeto"),
            "x": _num(item.get("x"), -1, 21, "La posición"), "y": _num(item.get("y"), -1, 21, "La posición"),
            "z": _num(item.get("z"), 0, 6, "La altura del objeto"),
            "rot": _num(item.get("rot", 0), -3600, 3600, "El giro") % 360,
            "w": _num(item.get("w"), 0.02, 10, "El ancho del objeto"), "d": _num(item.get("d"), 0.02, 10, "El fondo del objeto"),
            "h": _num(item.get("h"), 0.02, 6, "El alto del objeto"),
        })
    for kind, name in (("router", "router"), ("xiaomi", "Xiaomi")):
        if sum(o["kind"] == kind for o in objects) != 1:
            raise RoomError(f"Tiene que haber exactamente un {name}")
    out["objects"] = objects
    zones, seen = [], set()
    items = room.get("zones", [])
    if not isinstance(items, list) or len(items) > 12:
        raise RoomError("La lista de zonas no es válida")
    for item in items:
        if not isinstance(item, dict):
            raise RoomError("Hay una zona no válida")
        zid = _text(item.get("id"), "El identificador de zona")
        if zid in seen:
            raise RoomError("Hay zonas repetidas")
        seen.add(zid)
        zones.append({"id": zid, "name": _text(item.get("name"), "El nombre de la zona"),
                      "x": _num(item.get("x"), 0, 20, "La zona"), "y": _num(item.get("y"), 0, 20, "La zona"),
                      "r": _num(item.get("r"), 0.3, 5, "El radio de la zona")})
    out["zones"] = zones
    return out


def _area(poly):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def link_geometry(room: dict, freq_mhz) -> dict:
    """Distancia del enlace y radio de la primera zona de Fresnel en su punto medio.

    Es la región donde un cuerpo altera más la señal. Es teoría de propagación, no una medición.
    """
    by = {o["kind"]: o for o in room["objects"]}
    a, b = by["router"], by["xiaomi"]
    dist = math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"]))
    wavelength = 299.792458 / freq_mhz if freq_mhz else None
    return {"distance_m": round(dist, 2), "freq_mhz": freq_mhz,
            "wavelength_m": round(wavelength, 4) if wavelength else None,
            "fresnel_m": round(math.sqrt(wavelength * dist) / 2, 3) if wavelength else None}


def adjacency(room: dict) -> dict:
    """Zonas vecinas: las que están a menos de 1,6 veces la separación mínima. Usado por el filtro temporal."""
    zones = room.get("zones", [])
    out = {}
    for z in zones:
        others = sorted((math.dist((z["x"], z["y"]), (o["x"], o["y"])), o["id"]) for o in zones if o is not z)
        out[z["id"]] = [oid for d, oid in others if d <= 1.6 * others[0][0]] if others else []
    return out
