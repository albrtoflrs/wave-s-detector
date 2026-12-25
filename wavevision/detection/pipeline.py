"""Cadena completa ventana → características → anomalía/modelo → estado.

La usan por igual la detección en vivo y la evaluación con grabaciones, de modo que las métricas
describen el mismo código que ve el usuario.
"""

from __future__ import annotations

from ..acquisition.engine import PRIMARY
from ..ml.models import predict_proba
from ..signal.features import window_features
from ..tracking.hmm import ZoneFilter
from . import states as st
from .baseline import AdaptiveLevel, anomaly_score

ZONE_CONFIDENCE = 0.6
SHIFT_SUSTAIN_S = 20.0


def merged_features(windows: dict, period_s) -> dict | None:
    """Une las características de todos los receptores. El principal es obligatorio."""
    primary = window_features(windows.get(PRIMARY, []), period_s)
    if primary is None:
        return None
    out = dict(primary)
    for name, samples in windows.items():
        if name != PRIMARY:
            extra = window_features(samples, period_s)
            if extra:
                out.update({f"{name}.{key}": value for key, value in extra.items()})
    return out


class Pipeline:
    def __init__(self, baseline=None, models=None, gates=None, sensitivity=0.5, adjacency=None):
        self.baseline = baseline
        self.models = models or {}
        self.gates = gates or {}
        self.on = st.threshold_for(sensitivity)
        self.trigger = st.Hysteresis(self.on, 0.7 * self.on)
        self.motion = st.Hysteresis(0.6, 0.4)
        self.level = AdaptiveLevel(baseline["level"]) if baseline else None
        zone_model = self.models.get("zona")
        self.zones = ZoneFilter(zone_model["classes"], adjacency=adjacency) if zone_model else None
        self.shift_since = None
        self.started_t = None

    def _passed(self, task) -> bool:
        return bool(self.gates.get(task, {}).get("passed"))

    def _model(self, task, features):
        model = self.models.get(task)
        return predict_proba(model, features) if model else None

    def step(self, t: float, windows: dict, quality: str = "buena", band=None) -> dict:
        if self.started_t is None:
            self.started_t = t
        period = self.baseline["period_s"] if self.baseline else None
        out = {"t": t, "state": st.UNSTABLE, "score": None, "p_motion": None, "zone": None,
               "zone_p": None, "level_shift": None, "features": None, "note": None, "moving": False}

        if quality in ("sin_datos", "sin_senal"):
            self._reset_activity()
            out["state"] = st.NO_SIGNAL if t - self.started_t > 8 else st.STARTING
            return out
        features = merged_features(windows, period)
        out["features"] = features
        if features is None:
            out["state"] = st.STARTING if t - self.started_t < 60 else st.UNSTABLE
            return out
        if quality in ("irregular", "congelada"):
            self._reset_activity()
            return out
        if self.baseline is None:
            out["state"] = st.UNSTABLE if features["desv"] > 2.5 else st.STABLE
            out["note"] = "Sin calibrar: graba la habitación vacía para poder detectar perturbaciones."
            return out
        if band and self.baseline.get("band") and band != self.baseline["band"]:
            self._reset_activity()
            out["note"] = (f"El Xiaomi está en {band} GHz y este perfil se calibró en "
                           f"{self.baseline['band']} GHz. Cambia de banda o de perfil.")
            return out

        score = anomaly_score(features, self.baseline)
        out["score"] = round(score, 3)
        anomalous = self.trigger.step(t, score)
        proba = self._model("movimiento", features)
        if proba is not None:
            out["p_motion"] = round(proba.get("movimiento", 0.0), 3)
            moving = self.motion.step(t, out["p_motion"])
        else:
            moving = anomalous
        out["moving"] = moving
        shift = self.level.update(t, features["mediana"], score, anomalous or moving)
        out["level_shift"] = round(shift, 2)

        if moving and self._passed("movimiento"):
            out["state"] = st.MOTION
            self._locate(features, out)
        elif anomalous or moving:
            out["state"] = st.PERTURBATION
            if moving and proba is not None:
                out["note"] = "Compatible con movimiento según un modelo todavía sin validar."
        else:
            if self.zones:
                self.zones.reset()
            out["state"] = st.STABLE
            if abs(shift) > self.baseline["level_tol"]:
                self.shift_since = self.shift_since if self.shift_since is not None else t
                if t - self.shift_since >= SHIFT_SUSTAIN_S:
                    out["state"] = st.INDETERMINATE
            else:
                self.shift_since = None
        return out

    def _locate(self, features, out) -> None:
        if self._passed("direccion"):
            proba = self._model("direccion", features)
            if proba:
                label, p = max(proba.items(), key=lambda kv: kv[1])
                if p >= 0.7:
                    out["state"] = {"entrada": st.ENTRY, "salida": st.EXIT}.get(label, out["state"])
        if self.zones is None or not self._passed("zona"):
            return
        likelihood = self._model("zona", features)
        if likelihood is None:
            return
        belief = self.zones.step(likelihood)
        zone, p = max(belief.items(), key=lambda kv: kv[1])
        if p >= ZONE_CONFIDENCE:
            out["zone"], out["zone_p"] = zone, round(p, 3)
            if out["state"] == st.MOTION:
                out["state"] = st.ZONE
        elif out["state"] == st.MOTION:
            out["state"] = st.UNKNOWN_POSITION

    def _reset_activity(self) -> None:
        self.trigger.active = self.motion.active = False
        self.trigger._above_since = self.motion._above_since = None
        self.shift_since = None
        if self.zones:
            self.zones.reset()
