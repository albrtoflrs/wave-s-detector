import json
import math

import pytest

from tests import scan
from wavevision.mapping import roomplan
from wavevision.mapping.room import RoomError, default_room, validate

RECT = [(0, 0), (4, 0), (4, 5), (0, 5)]
ELE = [(0, 0), (4, 0), (4, 3), (2.4, 3), (2.4, 5), (0, 5)]
DOORS = [(0.8, 0, 0), (4, 3.9, math.pi / 2), (1.0, 5, math.pi)]
WINDOWS = [(0, 2.5, -math.pi / 2)]
THINGS = [("bed", 3.1, 1.2, math.pi / 2, (1.4, 0.5, 2.0), "high"), ("storage", 0.3, 3.5, 0, (0.6, 2.1, 1.2), "low"), ("storage", 2, 0.3, 0, (1, 0.7, 0.4), "high")]


def by(room, name):
    return next(o for o in room["objects"] if o["name"] == name)


def distances(room):
    """Distancias entre elementos: no dependen del giro del plano."""
    names = ["Puerta 1", "Puerta 2", "Puerta 3", "Ventana", "Cama", "Armario"]
    points = [(by(room, n)["x"], by(room, n)["y"]) for n in names]
    return [math.dist(a, b) for i, a in enumerate(points) for b in points[i + 1:]]


def handed(room):
    """Signo del triángulo puerta 1, puerta 2, puerta 3: cambia si el plano sale en espejo."""
    a, b, c = (by(room, f"Puerta {n}") for n in (1, 2, 3))
    return (b["x"] - a["x"]) * (c["y"] - a["y"]) - (c["x"] - a["x"]) * (b["y"] - a["y"])


@pytest.mark.parametrize("turn", [0, 0.4, -0.7, 2.2, math.pi / 2, 4.0])
@pytest.mark.parametrize("floor", [True, False])
def test_rotated_scan_recovers_the_room(turn, floor):
    straight, _ = roomplan.convert(scan.make(RECT, DOORS, WINDOWS, THINGS), default_room())
    room, _ = roomplan.convert(scan.make(RECT, DOORS, WINDOWS, THINGS, turn, (3, -7), floor=floor), default_room())
    assert sorted((room["width"], room["length"])) == pytest.approx([4, 5], abs=0.02)
    assert room["height"] == 2.4 and len(room["floor"]) == 4
    assert distances(room) == pytest.approx(distances(straight), abs=0.02)
    assert handed(room) == pytest.approx(handed(straight), abs=0.1) and abs(handed(room)) > 1


def test_details_of_a_straight_scan():
    room, notes = roomplan.convert(scan.make(RECT, DOORS, WINDOWS, THINGS), default_room())
    bed = by(room, "Cama")
    assert (bed["x"], bed["y"], bed["z"], bed["rot"]) == pytest.approx((3.1, 1.2, 0, 90), abs=0.01)
    assert (bed["w"], bed["d"], bed["h"]) == (1.4, 2.0, 0.5)
    assert by(room, "Ventana")["z"] == pytest.approx(1.0) and by(room, "Mueble bajo")["kind"] == "mueble"
    assert {z["id"] for z in room["zones"]} == {"puerta_1", "puerta_2", "puerta_3", "centro"}
    assert sum(o["kind"] in ("router", "xiaomi") for o in room["objects"]) == 2
    assert any("1 objeto dudoso" in n for n in notes) and any("4,00 × 5,00 m, 3 puertas." in n for n in notes)
    assert validate(json.loads(json.dumps(room))) == room


@pytest.mark.parametrize("floor", [True, False])
def test_l_shape(floor):
    room, _ = roomplan.convert(scan.make(ELE, turn=0.3, floor=floor), default_room())
    assert len(room["floor"]) == 6
    assert roomplan._area(room["floor"]) == pytest.approx(4 * 3 + 2.4 * 2, abs=0.1)


def variants():
    base = scan.make(RECT, DOORS, WINDOWS, THINGS, 0.4)

    def edit(fn):
        copy = json.loads(json.dumps(base))
        for group in roomplan.SURFACES + ("objects",):
            for item in copy[group]:
                fn(item)
        return copy

    yield "envuelto", {"project": {"name": "x", "rooms": [{"capturedRoom": base}]}}
    yield "categoria_texto", edit(lambda i: i.update(category=next(iter(i["category"])), confidence="high"))
    yield "matriz_columnas", edit(lambda i: i.update(transform=[i["transform"][k:k + 4] for k in range(0, 16, 4)]))
    yield "matriz_filas", edit(lambda i: i.update(transform=[i["transform"][c * 4 + r] for r in range(4) for c in range(4)]))
    yield "medidas_objeto", edit(lambda i: i.update(dimensions=dict(zip("xyz", i["dimensions"]))))
    yield "superficies", {"surfaces": [i for g in roomplan.SURFACES for i in base[g]], "objects": base["objects"]}


@pytest.mark.parametrize("name,data", list(variants()))
def test_known_variants(name, data):
    expected, _ = roomplan.convert(scan.make(RECT, DOORS, WINDOWS, THINGS, 0.4), default_room())
    room, _ = roomplan.convert(data, default_room())
    assert distances(room) == pytest.approx(distances(expected), abs=0.02)


def test_rejects_what_it_does_not_understand():
    for bad in ({}, {"walls": []}, {"walls": [{"a": 1}, 3]}, {"walls": "x"}, {"rooms": [[[[[[[[1]]]]]]]]}, scan.make([(0, 0), (30, 0), (30, 5), (0, 5)])):
        with pytest.raises(RoomError):
            roomplan.convert(bad, default_room())


def test_missing_walls_fall_back_to_a_rectangle():
    data = scan.make(RECT, floor=False)
    data["walls"] = [data["walls"][0], data["walls"][2]]
    room, notes = roomplan.convert(data, default_room())
    assert (room["width"], room["length"]) == pytest.approx((4, 5), abs=0.02) and any("Forma" in n for n in notes)


GAPS = {"doors": [(0, 1.0, 0.9, 2.0, 0)], "openings": [(1, 3.0, 0.8, 2.5, 0), (2, 3.2, 0.7, 2.0, 0)], "windows": [(3, 2.0, 1.2, 1.1, 1.0)]}


@pytest.mark.parametrize("options", [{}, {"turn": 1.93, "shift": (2, -1)}, {"turn": -0.6, "unit": "ft"}, {"turn": 3.0, "centers": False}])
def test_line_plan(options):
    room, notes = roomplan.convert(scan.make_lines(RECT, **GAPS, **options), default_room())
    assert sorted((room["width"], room["length"])) == pytest.approx([4, 5], abs=0.02) and room["height"] == 2.5
    doors = [by(room, f"Puerta {n}") for n in (1, 2, 3)]
    straight = [(1.0, 0), (4, 3.0), (0.8, 5)]
    for (i, a), (j, b) in (((0, doors[0]), (1, doors[1])), ((1, doors[1]), (2, doors[2])), ((0, doors[0]), (2, doors[2]))):
        assert math.dist((a["x"], a["y"]), (b["x"], b["y"])) == pytest.approx(math.dist(straight[i], straight[j]), abs=0.02)
    assert handed(room) == pytest.approx((4 - 1.0) * (5 - 0) - (0.8 - 1.0) * (3.0 - 0), abs=0.3)  # mismo sentido: no está en espejo
    assert [d["w"] for d in doors] == pytest.approx([0.9, 0.8, 0.7], abs=0.01)
    assert by(room, "Ventana")["z"] == pytest.approx(1.0, abs=0.01)
    assert any("no trae muebles" in n for n in notes)
    assert "x" * 100 not in json.dumps(room)  # las fotos no pasan


def test_line_plan_with_broken_parts():
    data = scan.make_lines(RECT, **GAPS)
    data["rooms"][0]["walls"].append({"id": "mala", "startPoint": None, "endPoint": {"x": "a"}})
    data["rooms"][0]["doors"].append({"wallID": "no_existe"})
    data["rooms"][0]["floorPolygon"] = None
    room, _ = roomplan.convert(data, default_room())
    assert len(room["floor"]) == 4 and sum(o["kind"] == "puerta" for o in room["objects"]) == 3
