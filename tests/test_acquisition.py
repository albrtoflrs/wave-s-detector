import json

import pytest

from tests import synth
from wavevision.acquisition import sample as q
from wavevision.acquisition.engine import PRIMARY, AcquisitionEngine
from wavevision.acquisition.sources import SourceError, parse_proc_wireless, parse_termux
from wavevision.acquisition.stream import ReceiverStream, collapse, estimate_refresh
from wavevision.config import Config


def reading(rssi=-50, freq=5180, link=433, connected=True):
    return {"rssi": rssi, "freq": freq, "link_mbps": link, "connected": connected}


def test_parse_termux_real_format_drops_identifiers():
    out = parse_termux(json.dumps({
        "bssid": "02:00:00:00:00:00", "frequency_mhz": 5180, "ip": "192.168.1.5", "link_speed_mbps": 433,
        "mac_address": "02:00:00:00:00:00", "network_id": 1, "rssi": -42, "ssid": "<unknown ssid>",
        "ssid_hidden": True, "supplicant_state": "COMPLETED"}))
    assert out == {"rssi": -42, "freq": 5180, "link_mbps": 433, "connected": True}


def test_parse_termux_disconnected_and_errors():
    out = parse_termux('{"rssi": -127, "frequency_mhz": -1, "link_speed_mbps": -1, "supplicant_state": "DISCONNECTED"}')
    assert not out["connected"] and out["freq"] is None and out["link_mbps"] is None
    for bad in ("no json", "[]", '{"API_ERROR": "Location needs to be enabled"}'):
        with pytest.raises(SourceError):
            parse_termux(bad)


def test_parse_proc_wireless():
    text = "Inter-| sta-|\n face | tus |\n wlan0: 0000   70.  -40.  -256        0\n"
    assert parse_proc_wireless(text)["rssi"] == -40
    with pytest.raises(SourceError):
        parse_proc_wireless("Inter-|\n face |\n")


def test_quality_flags():
    s = ReceiverStream("x", 1.0)
    assert s.add(reading(-50), 0, 0, "t").usable
    assert s.add(reading(-50), 1, 1, "t").repeated
    assert q.BAND_CHANGE in s.add(reading(-60, 2437), 2, 2, "t").flags
    assert q.INVALID in s.add(reading(0), 3, 3, "t").flags
    assert q.DISCONNECTED in s.add(reading(-127, connected=False), 4, 4, "t").flags
    assert q.RECONNECT in s.add(reading(-60, 2437), 5, 5, "t").flags
    assert q.GAP in s.add(reading(-61, 2437), 30, 30, "t").flags
    assert q.FROZEN in s.add(reading(-61, 2437), 200, 200, "t").flags


def test_refresh_rate_is_not_the_query_rate():
    r = estimate_refresh(synth.samples("movimiento", 180, refresh=3.0, poll=0.5, seed=1))
    assert r["resolved"] and 2.5 <= r["period_s"] <= 3.5
    assert r["poll_s"] == pytest.approx(0.5)
    fast = estimate_refresh(synth.samples("movimiento", 60, refresh=0.5, poll=0.5, seed=1))
    assert not fast["resolved"] and fast["period_s"] <= 1.0


def test_refresh_unknown_when_signal_does_not_change():
    assert estimate_refresh(synth.samples("reposo", 60, spread=0.0))["period_s"] is None


def test_collapse_removes_cached_repeats():
    s = synth.samples("movimiento", 30, refresh=3.0, poll=0.5, seed=2)
    assert len(s) == 60 and 9 <= len(collapse(s, 3.0)) <= 12


@pytest.fixture
def engine(tmp_path):
    clock = {"t": 100.0}
    e = AcquisitionEngine(Config(tmp_path / "c.json"), source_factory=lambda pref: None, clock=lambda: clock["t"])
    e.clock_value = clock
    yield e
    e.stop()


def test_engine_ignores_data_when_off(engine):
    assert engine.push(PRIMARY, {"rssi": -50}, "app") is None and engine.streams == {}


def test_engine_push_validation_and_segment(engine):
    engine.start()
    assert engine.summary()["problem"]
    engine.push(PRIMARY, {"rssi": "-50", "freq": 5180}, "app")
    assert engine.summary()["problem"] is None
    for bad in ({"rssi": 5}, {"rssi": "x"}, {}, {"rssi": -50, "freq": 1}, {"rssi": float("inf")}):
        with pytest.raises(ValueError):
            engine.push(PRIMARY, bad, "app")
    with pytest.raises(ValueError):
        engine.push("../x", {"rssi": -50}, "app")
    engine.clock_value["t"] += 1
    engine.push(PRIMARY, {"rssi": -60, "freq": 2437}, "app")
    assert [s.rssi for s in engine.windows(60)[PRIMARY]] == [-60]  # solo desde el cambio de banda
    engine.paused = True
    assert engine.push(PRIMARY, {"rssi": -50}, "app") is None
