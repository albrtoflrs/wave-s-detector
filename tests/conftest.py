import random

import pytest

from wavevision import core as core_module
from wavevision.hardware import device


@pytest.fixture(autouse=True)
def no_android(monkeypatch):
    """Las pruebas nunca llaman a órdenes del sistema."""
    monkeypatch.setattr(device, "run", lambda args, timeout=6.0: None)


class Rig:
    """Núcleo con reloj controlado y señal sintética inyectada por la entrada de receptores."""

    def __init__(self, folder):
        self.now = 1000.0
        self.core = core_module.Core(folder, source_factory=lambda pref: None, clock=lambda: self.now)
        self.rng = random.Random(1)
        self.value = -55

    def play(self, kind, seconds, freq=5180):
        sigma = {"reposo": 0.35, "movimiento": 3.0}[kind]
        for _ in range(int(seconds)):
            if int(self.now) % 3 == 0:
                self.value = round(-55 + self.rng.gauss(0, sigma))
            if self.core.mode != "off":
                self.core.engine.push("xiaomi", {"rssi": self.value, "freq": freq, "link_mbps": 433}, "test")
            self.now += 1
            self.core.tick()

    def record(self, exercise, purpose="entrenar", labels=None, **kw):
        self.core.record(exercise, purpose, labels, **kw)
        rec = self.core.recorder
        kind = rec["labels"]["movimiento"]
        self.play(kind, rec["starts"] - self.now + rec["seconds"] + 2)
        assert self.core.mode == "off", "la grabación no terminó"

    def job(self):
        import time

        for _ in range(3000):
            if not self.core.job["running"]:
                return self.core.job
            time.sleep(0.01)
        raise AssertionError("el cálculo no terminó")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setattr(core_module, "TICK_S", 3600)  # los ciclos los marca la prueba
    r = Rig(tmp_path)
    yield r
    r.core.close()
