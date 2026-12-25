"""Características por ventana. Se calculan sobre actualizaciones reales, no sobre consultas repetidas."""

from __future__ import annotations

from ..acquisition.stream import collapse, estimate_refresh
from . import dsp

MIN_UPDATES = 4
DEFAULT_PERIOD_S = 3.0  # sondeo por defecto documentado por Android


def window_features(samples, period_s=None) -> dict | None:
    """Devuelve las características o None si la ventana no tiene datos suficientes."""
    kept = collapse(samples, period_s or DEFAULT_PERIOD_S)
    if len(kept) < MIN_UPDATES:
        return None
    x = [float(s.rssi) for s in kept]
    t = [s.t - kept[0].t for s in kept]
    diffs = [abs(b - a) for a, b in zip(x, x[1:])]
    out = {
        "media": dsp.mean(x),
        "mediana": dsp.median(x),
        "desv": dsp.std(x),
        "mad": dsp.mad(x),
        "iqr": dsp.iqr(x),
        "rango": max(x) - min(x),
        "salto_medio": dsp.mean(diffs),
        "salto_max": max(diffs),
        "cambios": sum(d > 0 for d in diffs) / len(diffs),
        "pendiente": dsp.slope(t, x),
        "entropia": dsp.entropy(x),
    }
    links = [float(s.link_mbps) for s in kept if s.link_mbps]
    if len(links) == len(kept):
        out["enlace_media"] = dsp.mean(links)
        out["enlace_desv"] = dsp.std(links)
    rtts = [s.rtt_ms for s in samples if s.rtt_ms is not None]
    if len(rtts) >= 4:
        out["rtt_mediana"] = dsp.median(rtts)
        out["rtt_mad"] = dsp.mad(rtts)
    return out


def adaptive_window(base_s: float, period_s: float | None) -> float:
    """Amplía la ventana si el dispositivo refresca despacio, para reunir al menos 5 actualizaciones."""
    return min(30.0, max(base_s, 5.0 * (period_s or DEFAULT_PERIOD_S)))


def recording_windows(samples, window_s: float, hop_s: float | None = None, period_s=None) -> list[dict]:
    """Trocea una grabación en ventanas. Cada una lleva su instante final relativo."""
    usable = [s for s in samples if s.usable]
    if not usable:
        return []
    period = period_s or estimate_refresh(usable)["period_s"]
    hop = hop_s or window_s / 2
    start, end, out = usable[0].t, usable[-1].t, []
    edge = start + window_s
    while edge <= end + 1.0:
        chunk = [s for s in usable if edge - window_s <= s.t <= edge]
        features = window_features(chunk, period)
        if features:
            out.append({"t": edge - start, "features": features,
                        "series": [s.rssi for s in collapse(chunk, period or DEFAULT_PERIOD_S)]})
        edge += hop
    return out
