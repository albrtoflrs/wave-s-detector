import copy

import pytest

from wavevision.mapping import coverage, room


def test_default_room_is_valid_and_has_three_doors():
    r = room.validate(room.default_room())
    assert sum(o["kind"] == "puerta" for o in r["objects"]) == 3 and r["provisional"]


@pytest.mark.parametrize("change", [
    lambda r: r.update(width=0), lambda r: r.update(width=float("nan")), lambda r: r.update(floor=[[0, 0], [1, 1]]),
    lambda r: r.update(floor=[[0, 0], [1, 0], "x"]), lambda r: r["objects"].pop(0), lambda r: r["objects"].append(dict(r["objects"][0])),
    lambda r: r["objects"][0].update(kind="dragon"), lambda r: r["objects"][0].update(x="1"), lambda r: r.update(objects=None),
    lambda r: r["zones"].append("x"), lambda r: r.update(name=""),
])
def test_invalid_rooms_are_rejected(change):
    r = copy.deepcopy(room.default_room())
    change(r)
    with pytest.raises(room.RoomError):
        room.validate(r)


def test_unknown_keys_are_dropped():
    r = room.default_room()
    r["objects"][0]["script"] = "<img>"
    assert "script" not in room.validate(r)["objects"][0]


def test_fresnel_radius():
    g = room.link_geometry(room.default_room(), 5180)
    assert 4.5 < g["distance_m"] < 4.6 and 0.24 < g["fresnel_m"] < 0.27
    assert room.link_geometry(room.default_room(), None)["fresnel_m"] is None


def test_l_shaped_floor():
    poly = [[0, 0], [4, 0], [4, 2], [2, 2], [2, 5], [0, 5]]
    assert coverage.inside(poly, 1, 4) and not coverage.inside(poly, 3, 4)
