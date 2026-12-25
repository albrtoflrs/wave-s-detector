"""Convierte un escaneo LiDAR de iPhone (RoomPlan de Apple, exportado en JSON) al plano editable.

El escaneo solo sirve para dibujar la habitación: no participa en la detección. El formato exacto
depende de la app que exporta, así que se aceptan las variantes conocidas y se rechaza el resto:

- RoomPlan de Apple: cada elemento con medidas y matriz 4×4. Metros, Y hacia arriba.
- Plano por líneas: paredes con punto inicial y final, y puertas situadas sobre su pared.

Aquí x = X, y = Z, z = altura. Las fotos y la ubicación que puedan venir en el archivo se ignoran.
"""

from __future__ import annotations

import math

from .room import KINDS, MAX_OBJECTS, RoomError, validate

FURNITURE = {
    "bed": ("cama", "Cama"), "storage": ("armario", "Armario"), "table": ("mesa", "Mesa"), "chair": ("silla", "Silla"),
    "sofa": ("mueble", "Sofá"), "television": ("mueble", "Televisor"), "refrigerator": ("mueble", "Nevera"),
    "stove": ("mueble", "Cocina"), "oven": ("mueble", "Horno"), "dishwasher": ("mueble", "Lavavajillas"),
    "washerdryer": ("mueble", "Lavadora"), "sink": ("mueble", "Lavabo"), "toilet": ("mueble", "Inodoro"),
    "bathtub": ("mueble", "Bañera"), "fireplace": ("mueble", "Chimenea"), "stairs": ("mueble", "Escaleras"),
}
SURFACES = ("walls", "doors", "windows", "openings", "floors")
UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "ft": 0.3048, "in": 0.0254}


def _find_rooms(node, depth=0) -> list[dict]:
    """Busca la habitación aunque la app la haya envuelto en su propio proyecto."""
    if depth > 6:
        return []
    if isinstance(node, dict):
        if isinstance(node.get("walls"), list) and node["walls"]:
            return [node]
        if isinstance(node.get("surfaces"), list):
            grouped: dict = {name: [] for name in SURFACES}
            for item in node["surfaces"]:
                key = _category(item) + "s"
                if key in grouped:
                    grouped[key].append(item)
            if grouped["walls"]:
                return [{**node, **grouped}]
        node = list(node.values())
    if isinstance(node, list):
        return [room for child in node if isinstance(child, (dict, list)) for room in _find_rooms(child, depth + 1)]
    return []


def _point(value, scale):
    try:
        x, y = float(value["x"]) * scale, float(value["y"]) * scale
    except (KeyError, TypeError, ValueError):
        return None
    return (x, y) if math.isfinite(x) and math.isfinite(y) else None


def _from_lines(room: dict, scale: float) -> dict:
    """Traduce el plano por líneas al formato de matrices, para que todo siga un único camino."""

    def size(item, key, default=0.0):
        value = item.get(key)
        return float(value) * scale if isinstance(value, (int, float)) and not isinstance(value, bool) else default

    def piece(category, x, y, angle, width, height, sill=0.0):
        c, s = math.cos(angle), math.sin(angle)
        return {"category": category, "dimensions": [width, height, 0.0],
                "transform": [c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0, x, sill + height / 2, y, 1]}

    lines, out = {}, {name: [] for name in SURFACES}
    for wall in room["walls"]:
        if not isinstance(wall, dict):
            continue
        a, b = _point(wall.get("startPoint"), scale), _point(wall.get("endPoint"), scale)
        if a is None or b is None or math.dist(a, b) < 0.05:
            continue
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        lines[wall.get("id")] = (a, angle)
        out["walls"].append(piece("wall", (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, angle, math.dist(a, b), size(wall, "height", 2.5)))
    for group in ("doors", "windows", "openings"):
        for item in room.get(group) if isinstance(room.get(group), list) else []:
            if not isinstance(item, dict) or item.get("wallID") not in lines:
                continue
            start, angle = lines[item["wallID"]]
            along = size(item, "offsetFromWallStart")  # distancia al centro del hueco
            x, y = _point(item.get("centerPoint"), scale) or (start[0] + math.cos(angle) * along, start[1] + math.sin(angle) * along)
            out[group].append(piece(group[:-1], x, y, angle, size(item, "width", 0.8), size(item, "height", 2.0), size(item, "sillHeight")))
    polygon = room.get("floorPolygon")
    corners = [_point(p, scale) for p in (polygon.get("points") or [] if isinstance(polygon, dict) else [])]
    if len(corners) >= 3 and all(corners):
        out["floors"] = [{"category": "floor", "dimensions": [0, 0, 0], "transform": [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1],
                          "polygonCorners": [[x, y, 0] for x, y in corners]}]
    return {**out, "objects": room.get("objects")}


def _category(item) -> str:
    value = item.get("category") if isinstance(item, dict) else None
    if isinstance(value, dict):
        value = next(iter(value), "")
    return str(value or "").replace("_", "").lower()


def _numbers(value, count) -> list[float] | None:
    if isinstance(value, dict):
        for keys in (("x", "y", "z"), ("width", "height", "depth"), ("width", "height", "length")):
            if all(k in value for k in keys):
                value = [value[k] for k in keys]
                break
    if isinstance(value, list) and value and all(isinstance(v, list) for v in value):
        value = [v for column in value for v in column]
    if not isinstance(value, list) or len(value) != count:
        return None
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        return None
    return [float(v) for v in value]


class _Piece:
    """Elemento del escaneo con su matriz 4×4 por columnas."""

    def __init__(self, item):
        size, m = _numbers(item.get("dimensions"), 3), _numbers(item.get("transform"), 16)
        if size is None or m is None:
            raise ValueError
        if not any(m[12:15]) and any((m[3], m[7], m[11])):  # matriz guardada por filas
            m = [m[row * 4 + col] for col in range(4) for row in range(4)]
        self.m, (self.w, self.h, self.d) = m, (abs(v) for v in size)
        self.x, self.up, self.y = m[12], m[13], m[14]
        self.angle = math.atan2(m[2], m[0])
        self.category = _category(item)
        confidence = item.get("confidence")
        self.low = "low" in (confidence if isinstance(confidence, dict) else [str(confidence).lower()])
        self.corners = [c for c in (_numbers(p, 3) for p in item.get("polygonCorners") or []) if c]

    def world(self, x, y, z=0.0) -> tuple[float, float]:
        m = self.m
        return m[0] * x + m[4] * y + m[8] * z + m[12], m[2] * x + m[6] * y + m[10] * z + m[14]

    @property
    def ends(self):
        return self.world(-self.w / 2, 0), self.world(self.w / 2, 0)


def _pieces(items) -> list[_Piece]:
    out = []
    for item in items if isinstance(items, list) else []:
        try:
            out.append(_Piece(item))
        except (ValueError, AttributeError):
            continue
    return out


def _tidy(points) -> list[tuple[float, float]]:
    """Une esquinas casi iguales y elimina las que quedan en mitad de una pared recta."""
    out: list = []
    for p in points:
        if not out or math.dist(p, out[-1]) > 0.08:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) <= 0.08:
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i, p in enumerate(out):
            a, b = out[i - 1], out[(i + 1) % len(out)]
            base = math.dist(a, b)
            if base < 1e-6 or abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / base < 0.04:
                del out[i]
                changed = True
                break
    return out


def _area(poly) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def _outline(walls, floors) -> tuple[list, bool]:
    """Contorno del suelo. Devuelve también si ha habido que aproximarlo con un rectángulo."""
    options = []
    for floor in floors:
        if len(floor.corners) >= 3:
            options.append([floor.world(*c) for c in floor.corners])
        elif floor.w > 0.5 and floor.h > 0.5:
            w, h = floor.w / 2, floor.h / 2
            options.append([floor.world(*c) for c in ((-w, -h), (w, -h), (w, h), (-w, h))])
    options = [p for p in map(_tidy, options) if 3 <= len(p) <= 24]
    if options:
        return max(options, key=_area), False

    # Sin suelo: se encadenan las paredes por sus extremos más próximos.
    pending = [w.ends for w in walls]
    chain = list(pending.pop(0))
    while pending:
        gap, index, flip = min((math.dist(chain[-1], ends[side]), i, side) for i, ends in enumerate(pending) for side in (0, 1))
        if gap > 1.2:
            break
        ends = pending.pop(index)
        corner = tuple((a + b) / 2 for a, b in zip(chain[-1], ends[flip]))
        chain[-1] = corner
        chain.append(ends[1 - flip])
    outline = _tidy(chain)
    if not pending and 3 <= len(outline) <= 24 and math.dist(chain[0], chain[-1]) < 1.2:
        return outline, False
    points = [p for w in walls for p in w.ends]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))], True


def convert(data, current: dict) -> tuple[dict, list[str]]:
    """Devuelve la habitación y los avisos para el usuario. No modifica la habitación actual."""
    found = _find_rooms(data)
    if not found:
        raise RoomError("Este archivo no es una habitación de WaveVision ni un escaneo que sepa leer")
    scan = max(found, key=lambda r: len(r["walls"]))
    if any(isinstance(w, dict) and "startPoint" in w for w in scan["walls"]):
        units = data.get("units") if isinstance(data, dict) else None
        scan = _from_lines(scan, UNITS.get(units.get("length") if isinstance(units, dict) else "m", 1.0))
    walls = _pieces(scan.get("walls"))
    if len(walls) < 2:
        raise RoomError("El escaneo no contiene paredes con medidas")
    notes = []
    if len(found) > 1:
        notes.append(f"El archivo tiene {len(found)} habitaciones: se ha usado la que tiene más paredes.")

    # Se endereza el plano según la pared más larga y se lleva la esquina a (0, 0).
    turn = max(walls, key=lambda w: w.w).angle % (math.pi / 2)
    if turn > math.pi / 4:
        turn -= math.pi / 2
    cos, sin = math.cos(-turn), math.sin(-turn)
    outline, boxed = _outline(walls, _pieces(scan.get("floors")))

    def straight(p):
        return p[0] * cos - p[1] * sin, p[0] * sin + p[1] * cos

    outline = [straight(p) for p in outline]
    if boxed:
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        outline = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
        notes.append("No se pudo cerrar el contorno: se ha dibujado un rectángulo. Ajústalo en «Forma».")
    left, top = min(p[0] for p in outline), min(p[1] for p in outline)
    floor = [[round(x - left, 3), round(y - top, 3)] for x, y in outline]
    width, length = max(p[0] for p in floor), max(p[1] for p in floor)
    if max(width, length) > 20:
        raise RoomError("El escaneo mide más de 20 metros: escanea solo tu habitación")
    base = min(w.up - w.h / 2 for w in walls)

    objects, zones, counts, doubtful = [], [], {}, 0
    # El escaneo no sabe cuál es el router: se conservan ambos dispositivos en su sitio relativo.
    for item in current["objects"]:
        if item["kind"] in ("router", "xiaomi"):
            objects.append({**item, "x": round(item["x"] / current["width"] * width, 3), "y": round(item["y"] / current["length"] * length, 3)})

    def place(piece, kind, name, **size):
        nonlocal doubtful
        if len(objects) >= MAX_OBJECTS:
            return None
        counts[name] = counts.get(name, 0) + 1
        number = counts[name]
        x, y = straight((piece.x, piece.y))
        entry = {
            "id": f"{kind}_{sum(o['kind'] == kind for o in objects) + 1}", "kind": kind,
            "name": f"{name} {number}" if kind == "puerta" or number > 1 else name,
            "x": round(min(width, max(0, x - left)), 3), "y": round(min(length, max(0, y - top)), 3),
            "z": round(min(5.0, max(0.0, piece.up - piece.h / 2 - base)), 3), "rot": round(math.degrees(piece.angle - turn) % 360, 1),
            "w": round(max(0.05, piece.w), 3), "d": round(max(0.05, piece.d), 3), "h": round(max(0.05, piece.h), 3), **size}
        doubtful += piece.low
        objects.append(entry)
        return entry

    middle = (sum(p[0] for p in floor) / len(floor), sum(p[1] for p in floor) / len(floor))
    for piece in _pieces(scan.get("doors")) + _pieces(scan.get("openings")):
        door = place(piece, "puerta", "Puerta", d=KINDS["puerta"][2], z=0.0)
        if door:
            reach = math.dist(middle, (door["x"], door["y"])) or 1.0
            step = min(0.8, reach) / reach
            zones.append({"id": door["id"], "name": door["name"], "r": 0.8, "x": round(door["x"] + (middle[0] - door["x"]) * step, 3),
                          "y": round(door["y"] + (middle[1] - door["y"]) * step, 3)})
    for piece in _pieces(scan.get("windows")):
        place(piece, "ventana", "Ventana", d=KINDS["ventana"][2])
    for piece in _pieces(scan.get("objects")):
        kind, name = FURNITURE.get(piece.category, ("mueble", "Mueble"))
        if piece.category == "storage" and piece.h < 1.2:
            kind, name = "mueble", "Mueble bajo"
        place(piece, kind, name)
    zones = zones[:11] + [{"id": "centro", "name": "Centro", "x": round(middle[0], 3), "y": round(middle[1], 3), "r": 0.9}]

    doors = sum(o["kind"] == "puerta" for o in objects)
    notes.append(f"Medidas del escaneo: {width:.2f} × {length:.2f} m, {doors} {'puerta' if doors == 1 else 'puertas'}. Compruébalas con una cinta métrica.".replace(".", ",", 2))
    notes.append("Coloca el router y el Xiaomi en su sitio: el escaneo no sabe dónde están.")
    if not any(o["kind"] not in ("router", "xiaomi", "puerta", "ventana") for o in objects):
        notes.append("El archivo no trae muebles: ponlos con «Añadir».")
    if doubtful:
        notes.append(f"{doubtful} {'objeto dudoso' if doubtful == 1 else 'objetos dudosos'} según el propio escáner. Revísalos.")
    room = validate({
        "name": current["name"], "width": width, "length": length, "floor": floor, "objects": objects, "zones": zones,
        "height": round(min(6.0, max(1.8, max(w.h for w in walls))), 2), "provisional": False})
    return room, notes
