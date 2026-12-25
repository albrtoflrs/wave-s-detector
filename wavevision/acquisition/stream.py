"""Flujo de un receptor: control de calidad y ritmo físico real de actualización."""

from __future__ import annotations

from collections import deque

from . import sample as q
from .sample import Sample

FROZEN_AFTER_S = 120.0
MAX_SAMPLES = 6000


def percentile(values, pct):
    ordered = sorted(values)
    if not ordered:
        return None
    pos = (len(ordered) - 1) * pct / 100.0
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def estimate_refresh(samples) -> dict:
    """Estima cada cuánto cambia de verdad el dato, sin confundirlo con cada cuánto se consulta.

    Un valor repetido puede ser caché o una señal que no ha variado, y desde fuera no se
    distinguen. Lo que sí es seguro es que un cambio exige una actualización real, así que el
    percentil bajo del tiempo entre cambios es una buena cota del periodo de actualización.
    """
    usable = [s for s in samples if s.usable]
    result = {"period_s": None, "poll_s": None, "changes": 0, "resolved": False, "repeat_ratio": None}
    if len(usable) < 3:
        return result
    polls = [b.t - a.t for a, b in zip(usable, usable[1:]) if b.t > a.t]
    if not polls:
        return result
    poll = percentile(polls, 50)
    changes = [b.t for a, b in zip(usable, usable[1:]) if b.rssi != a.rssi or b.link_mbps != a.link_mbps]
    result["poll_s"] = poll
    result["changes"] = len(changes)
    result["repeat_ratio"] = 1 - len(changes) / (len(usable) - 1)
    if len(changes) < 6:
        return result
    period = percentile([b - a for a, b in zip(changes, changes[1:])], 20)
    result["resolved"] = period > 1.5 * poll
    result["period_s"] = max(period, poll)
    return result


def collapse(samples, period_s) -> list[Sample]:
    """Quita las consultas repetidas dentro de un mismo periodo de actualización."""
    kept: list[Sample] = []
    for s in samples:
        if not s.usable:
            continue
        if not kept or s.rssi != kept[-1].rssi or s.link_mbps != kept[-1].link_mbps:
            kept.append(s)
        elif not period_s or s.t - kept[-1].t >= period_s * 0.95:
            kept.append(s)
    return kept


class ReceiverStream:
    """Historial reciente en memoria de un receptor. No escribe nada en disco."""

    def __init__(self, receiver: str, expected_poll_s: float = 1.0):
        self.receiver = receiver
        self.expected_poll_s = expected_poll_s
        self.samples: deque[Sample] = deque(maxlen=MAX_SAMPLES)
        self.counts = {"total": 0, "usable": 0, "repeated": 0, "errors": 0}
        self.flag_counts: dict[str, int] = {}
        self.last_error: str | None = None
        self._last_usable: Sample | None = None
        self._last_change_t: float | None = None
        self._was_disconnected = False

    def add(self, reading: dict, t: float, wall: float, source: str, latency_ms=None) -> Sample:
        s = Sample(
            t=t, wall=wall, receiver=self.receiver, source=source,
            rssi=reading.get("rssi"), freq=reading.get("freq"),
            link_mbps=reading.get("link_mbps"), rx_mbps=reading.get("rx_mbps"),
            rtt_ms=reading.get("rtt_ms"), connected=bool(reading.get("connected")),
            latency_ms=latency_ms,
        )
        prev = self._last_usable
        if not s.connected:
            s.flags.append(q.DISCONNECTED)
        elif s.rssi is None:
            s.flags.append(q.MISSING)
        elif not q.RSSI_MIN <= s.rssi <= q.RSSI_MAX:
            s.flags.append(q.INVALID)

        if s.usable:
            if self._was_disconnected:
                s.flags.append(q.RECONNECT)
            if prev is not None:
                if s.band and prev.band and s.band != prev.band:
                    s.flags.append(q.BAND_CHANGE)
                elif s.freq and prev.freq and s.freq != prev.freq:
                    s.flags.append(q.CHANNEL_CHANGE)
                if t - prev.t > max(5.0, 4 * self.expected_poll_s):
                    s.flags.append(q.GAP)
                s.repeated = s.rssi == prev.rssi and s.link_mbps == prev.link_mbps
            if not s.repeated or self._last_change_t is None:
                self._last_change_t = t
            elif t - self._last_change_t > FROZEN_AFTER_S:
                s.flags.append(q.FROZEN)
            self._last_usable = s
            self._was_disconnected = False
        elif q.DISCONNECTED in s.flags:
            self._was_disconnected = True

        self.counts["total"] += 1
        self.counts["usable"] += s.usable
        self.counts["repeated"] += s.repeated
        for flag in s.flags:
            self.flag_counts[flag] = self.flag_counts.get(flag, 0) + 1
        self.samples.append(s)
        self.last_error = None
        return s

    def error(self, message: str) -> None:
        self.counts["errors"] += 1
        self.last_error = message

    def since(self, t0: float) -> list[Sample]:
        out = []
        for s in reversed(self.samples):
            if s.t < t0:
                break
            out.append(s)
        out.reverse()
        return out

    @property
    def last(self) -> Sample | None:
        return self.samples[-1] if self.samples else None

    def segment(self, t0: float) -> list[Sample]:
        """Muestras desde t0 y posteriores al último cambio de banda, canal o reconexión."""
        window = self.since(t0)
        for index in range(len(window) - 1, -1, -1):
            if {q.BAND_CHANGE, q.CHANNEL_CHANGE, q.RECONNECT, q.GAP} & set(window[index].flags):
                return window[index:]
        return window

    def summary(self, now: float) -> dict:
        recent = self.since(now - 180)
        refresh = estimate_refresh(recent)
        last = self.last
        usable = [s for s in recent if s.usable]
        ratio = len(usable) / len(recent) if recent else 0.0
        if not recent or last is None or now - last.t > max(6.0, 5 * self.expected_poll_s):
            quality = "sin_datos"
        elif not last.usable:
            quality = "sin_senal"
        elif q.FROZEN in last.flags:
            quality = "congelada"
        elif ratio < 0.8:
            quality = "irregular"
        else:
            quality = "buena"
        return {
            "receiver": self.receiver,
            "quality": quality,
            "refresh": refresh,
            "usable_ratio": round(ratio, 3),
            "counts": dict(self.counts),
            "flags": dict(self.flag_counts),
            "last": last.to_dict() if last else None,
            "age_s": round(now - last.t, 2) if last else None,
            "error": self.last_error,
        }
