import pytest

from tests import synth
from wavevision import truth
from wavevision.acquisition.stream import ReceiverStream
from wavevision.config import Config
from wavevision.hardware import diagnostics




def status(rows, name):
    return next(r["status"] for r in rows if r["name"].startswith(name))


def test_capabilities_depend_on_measured_rate():
    assert status(diagnostics.capabilities(None, False), "Doppler") == truth.NO_DATA
    assert status(diagnostics.capabilities(0.33, True), "Doppler") == truth.INCOMPATIBLE
    assert status(diagnostics.capabilities(8.0, True), "Doppler") == truth.EXPERIMENTAL
    assert status(diagnostics.capabilities(None, False), "Leer") == truth.UNVALIDATED
    assert status(diagnostics.capabilities(0.33, True), "CSI") == truth.INCOMPATIBLE


def test_report_without_any_source(tmp_path):
    report = diagnostics.run_diagnostics(Config(tmp_path / "c.json"), 1, source_factory=lambda pref: None)
    assert report["signal"] is None
    assert any(c["id"] == "senal" and c["status"] == "fallo" and c["fix"] for c in report["checks"])
    text = diagnostics.as_text(report)
    assert "QUÉ PUEDE Y QUÉ NO PUEDE HACER" in text


def test_report_separates_queries_from_updates(tmp_path, monkeypatch):
    stream = ReceiverStream("diagnostico", 0.5)
    import time

    for s in synth.samples("movimiento", 45, refresh=3.0, poll=0.5, t0=time.monotonic() - 45):
        stream.add({"rssi": s.rssi, "freq": s.freq, "link_mbps": s.link_mbps, "connected": True}, s.t, s.wall, "termux", 300.0)
    monkeypatch.setattr(diagnostics, "measure", lambda *a, **k: stream)
    source = type("S", (), {"name": "termux"})()
    report = diagnostics.run_diagnostics(Config(tmp_path / "c.json"), 45, source_factory=lambda pref: source)
    assert report["signal"]["query_hz"] == pytest.approx(2, abs=0.1)
    assert 0.25 < report["signal"]["update_hz"] < 0.45
    assert status(report["capabilities"], "Leer") == truth.UNVALIDATED  # no se ejecutó en un Android
    assert next(c for c in report["checks"] if c["id"] == "ritmo")["status"] == "aviso"
