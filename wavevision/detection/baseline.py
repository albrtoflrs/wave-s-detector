"""Línea base de habitación vacía y anomalía no paramétrica (idea de RASID, arXiv:1105.6084)."""

from __future__ import annotations

from ..acquisition.stream import percentile

MIN_WINDOWS = 6
# El RSSI llega en dBm enteros: por debajo de estos valores no se distingue ruido de redondeo.
FLOORS = {"desv": 0.6, "salto_medio": 0.5}
LEVEL_SHIFT_DB = 3.0


def build_baseline(features: list[dict], window_s: float, period_s: float | None, band=None) -> dict | None:
    if len(features) < MIN_WINDOWS:
        return None
    limits = {}
    for key, floor in FLOORS.items():
        values = [f[key] for f in features]
        limits[key] = {"p50": percentile(values, 50), "p95": percentile(values, 95),
                       "limit": max(percentile(values, 99), floor)}
    levels = [f["mediana"] for f in features]
    level = percentile(levels, 50)
    return {
        "limits": limits, "level": level,
        "level_tol": max(LEVEL_SHIFT_DB, 1.5 * max(abs(v - level) for v in levels)),
        "windows": len(features), "window_s": window_s, "period_s": period_s, "band": band,
    }


def anomaly_score(features: dict, baseline: dict) -> float:
    """1.0 equivale al límite superior observado con la habitación vacía. No es una probabilidad."""
    parts = [features[key] / baseline["limits"][key]["limit"] for key in FLOORS]
    return sum(parts) / len(parts)


class AdaptiveLevel:
    """Sigue derivas ambientales lentas sin absorber actividad humana.

    Solo aprende si llevaba tiempo tranquilo y la ventana es claramente normal, a un ritmo
    limitado y sin alejarse nunca más de MAX_DRIFT dB del nivel calibrado.
    """

    QUIET_S = 60.0
    MAX_SCORE = 0.7
    MAX_STEP_DB = 1.0
    MAX_DRIFT_DB = 3.0
    RATE_PER_S = 1 / 900.0

    def __init__(self, calibrated: float):
        self.calibrated = calibrated
        self.level = calibrated
        self.quiet_since: float | None = None
        self.last_t: float | None = None

    def update(self, t: float, median: float, score: float, active: bool) -> float:
        shift = median - self.level
        if active or score > self.MAX_SCORE or abs(shift) > self.MAX_STEP_DB:
            self.quiet_since = None  # posible evento: congelar el aprendizaje
        elif self.quiet_since is None:
            self.quiet_since = t
        elif t - self.quiet_since >= self.QUIET_S and self.last_t is not None:
            self.level += shift * min(1.0, (t - self.last_t) * self.RATE_PER_S)
            low, high = self.calibrated - self.MAX_DRIFT_DB, self.calibrated + self.MAX_DRIFT_DB
            self.level = min(high, max(low, self.level))
        self.last_t = t
        return shift
