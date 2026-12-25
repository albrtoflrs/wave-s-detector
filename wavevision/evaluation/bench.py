"""Banco de pruebas: reproduce grabaciones con la misma cadena que la detección en vivo."""

from __future__ import annotations

import hashlib
import json

from ..acquisition.engine import PRIMARY
from ..acquisition.sample import BAND_CHANGE, CHANNEL_CHANGE, GAP, RECONNECT
from ..detection.pipeline import Pipeline
from ..signal.dsp import mean, median
from .metrics import classification, rate_per_hour, wilson

RESETS = {BAND_CHANGE, CHANNEL_CHANGE, RECONNECT, GAP}


def signature(*parts) -> str:
    """Huella de la configuración evaluada. Si cambia algo, la validación anterior deja de servir."""
    payload = json.dumps(parts, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def replay(samples, pipeline: Pipeline, window_s: float, hop_s=1.0) -> list[dict]:
    """Recorre una grabación como si llegara en directo."""
    if not samples:
        return []
    ordered = sorted(samples, key=lambda s: s.t)
    start, end = ordered[0].t, ordered[-1].t
    out, t, lo, hi = [], start + hop_s, 0, 0
    while t <= end + hop_s:
        while hi < len(ordered) and ordered[hi].t <= t:
            hi += 1
        while lo < hi and ordered[lo].t < t - window_s:
            lo += 1
        windows: dict = {}
        for s in ordered[lo:hi]:
            bucket = windows.setdefault(s.receiver, [])
            if RESETS & set(s.flags):
                bucket.clear()
            bucket.append(s)
        primary = windows.get(PRIMARY, [])
        last = primary[-1] if primary else None
        quality = "buena" if last and last.usable else "sin_senal"
        row = pipeline.step(t, windows, quality, last.band if last else None)
        out.append({"t": round(t - start, 2), **{k: row[k] for k in ("state", "moving", "score", "p_motion", "zone", "zone_p")}})
        t += hop_s
    return out


def _pipeline(ctx, gates):
    return Pipeline(ctx["baseline"], ctx["models"], gates, ctx["sensitivity"], ctx.get("adjacency"))


def evaluate_motion(recordings, ctx) -> dict:
    """Prueba de movimiento sobre grabaciones no usadas para entrenar."""
    truth, guess, delays = [], [], []
    false_events, quiet_seconds = 0, 0.0
    for rec in recordings:
        label = rec["labels"].get("movimiento")
        if label not in ("movimiento", "reposo"):
            continue
        # Se evalúa la misma decisión que, una vez validada, se mostraría como «movimiento probable».
        line = replay(rec["samples"], _pipeline(ctx, {}), ctx["window_s"])
        active = [row["moving"] for row in line]
        truth.append(label)
        guess.append("movimiento" if any(active) else "reposo")
        if label == "movimiento" and any(active):
            delays.append(line[active.index(True)]["t"])
        if label == "reposo":
            false_events += sum(b and not a for a, b in zip([False] + active, active))
            quiet_seconds += rec["seconds"]
    if not truth:
        return {"n": 0}
    result = classification(truth, guess, ["movimiento", "reposo"])
    result["false_per_hour"] = rate_per_hour(false_events, quiet_seconds)
    result["latency_s"] = {"mean": round(mean(delays), 1), "max": round(max(delays), 1), "n": len(delays)} if delays else None
    return result


def evaluate_task(task, recordings, ctx) -> dict:
    """Prueba de clasificación (zonas, dirección…) con el modelo activo de la tarea."""
    from ..ml.models import predict_proba
    from ..signal.features import recording_windows

    model = ctx["models"].get(task)
    if model is None:
        return {"n": 0, "error": "No hay ningún modelo activo para esta función."}
    truth, guess = [], []
    for rec in recordings:
        label = rec["labels"].get(task)
        if label not in model["classes"]:
            continue
        rows = [w["features"] for w in windows_of(rec["samples"], ctx["window_s"], ctx["period_s"], recording_windows)]
        probas = [p for p in (predict_proba(model, x) for x in rows) if p]
        if probas:
            truth.append(label)
            guess.append(max(model["classes"], key=lambda c: mean([p[c] for p in probas])))
    return classification(truth, guess, model["classes"]) if truth else {"n": 0}


def windows_of(samples, window_s, period_s, splitter) -> list[dict]:
    """Ventanas del receptor principal, ampliadas con las de otros receptores que coincidan en el tiempo."""
    by: dict = {}
    for s in samples:
        by.setdefault(s.receiver, []).append(s)
    main = splitter(by.get(PRIMARY, []), window_s, period_s=period_s)
    for name, items in by.items():
        if name == PRIMARY:
            continue
        extra = {round(w["t"]): w["features"] for w in splitter(items, window_s, period_s=period_s)}
        for w in main:
            for key, value in extra.get(round(w["t"]), {}).items():
                w["features"][f"{name}.{key}"] = value
    return main


# -- compuertas ----------------------------------------------------------
GOALS = {"precision": 0.85, "recall": 0.80, "false_per_hour": 1.0, "latency_s": 3.0}


def motion_gate(result: dict | None) -> dict:
    """Condiciones para mostrar «movimiento probable» como función validada en esta habitación."""
    if not result or not result.get("n"):
        return {"passed": False, "reasons": ["Aún no se ha hecho la prueba ciega de movimiento."], "goals": {}}
    moving, still = result["per_class"]["movimiento"], result["per_class"]["reposo"]
    fph = result["false_per_hour"]
    reasons = []
    if moving["support"] < 10 or still["support"] < 10:
        reasons.append(f"Muestra pequeña: {moving['support']} con movimiento y {still['support']} en reposo. Hacen falta 10 de cada.")
    p, r = moving["precision"], moving["recall"]
    if p["value"] is None or p["value"] < GOALS["precision"]:
        reasons.append("Precisión por debajo del 85 %.")
    if r["value"] is None or r["value"] < GOALS["recall"]:
        reasons.append("Sensibilidad por debajo del 80 %.")
    for metric in (p, r, still["recall"]):
        if metric["ci95"] and metric["ci95"][0] <= 0.5:
            reasons.append("El intervalo de confianza todavía incluye el azar: hacen falta más ensayos o mejores resultados.")
            break
    latency = result.get("latency_s")
    goals = {
        "precision": bool(p["value"] and p["value"] >= GOALS["precision"]),
        "recall": bool(r["value"] and r["value"] >= GOALS["recall"]),
        # Solo se da por cumplido si la cota superior también lo cumple.
        "false_per_hour": bool(fph["upper95"] is not None and fph["upper95"] < GOALS["false_per_hour"]),
        "latency_s": bool(latency and latency["mean"] < GOALS["latency_s"]),
    }
    return {"passed": not reasons, "reasons": reasons, "goals": goals}


def class_gate(result: dict | None, days: int = 1) -> dict:
    if not result or not result.get("n"):
        return {"passed": False, "strict": False, "reasons": [result.get("error") if result and result.get("error") else "Aún no se ha hecho la prueba ciega."]}
    k, reasons = len(result["classes"]), []
    supports = [c["support"] for c in result["per_class"].values()]
    if min(supports) < 8:
        reasons.append("Hacen falta al menos 8 ensayos ciegos por categoría.")
    weak = [name for name, c in result["per_class"].items() if (c["recall"]["value"] or 0) < 0.6]
    if weak:
        reasons.append("No se reconocen con fiabilidad: " + ", ".join(weak) + ".")
    ci = wilson(result["accuracy"]["hits"], result["n"])
    if ci[0] < 1 / k + 0.1:
        reasons.append("El resultado no supera claramente al azar.")
    passed = not reasons
    strict = passed and k >= 3 and days >= 2 and (result["balanced_accuracy"] or 0) >= 0.8
    return {"passed": passed, "strict": strict, "reasons": reasons}


# -- comparaciones -------------------------------------------------------
def compare_groups(recordings, window_s, period_s=None, key="band") -> list[dict]:
    """Compara bandas, posiciones o perfiles: ruido en reposo frente a respuesta al movimiento."""
    from ..acquisition.stream import estimate_refresh
    from ..signal.features import recording_windows

    groups: dict = {}
    for rec in recordings:
        name, label = rec.get(key), rec["labels"].get("movimiento")
        if not name or not label:
            continue
        g = groups.setdefault(name, {"reposo": [], "movimiento": [], "periods": [], "level": []})
        usable = [s for s in rec["samples"] if s.receiver == PRIMARY]
        g["periods"].append(estimate_refresh(usable)["period_s"])
        rows = [w["features"] for w in recording_windows(usable, window_s, period_s=period_s)]
        if rows:
            g[label].append(median([r["desv"] for r in rows]))
            g["level"].append(median([r["mediana"] for r in rows]))
    out = []
    for name, g in groups.items():
        still, moving = g["reposo"], g["movimiento"]
        auc = None
        if still and moving:
            auc = sum((m > s) + 0.5 * (m == s) for m in moving for s in still) / (len(moving) * len(still))
        periods = [p for p in g["periods"] if p]
        out.append({
            "name": name, "n_still": len(still), "n_moving": len(moving),
            "noise": round(median(still), 2) if still else None,
            "response": round(median(moving), 2) if moving else None,
            "auc": round(auc, 3) if auc is not None else None,
            "level": round(median(g["level"]), 1) if g["level"] else None,
            "refresh_s": round(median(periods), 2) if periods else None,
            "enough": len(still) >= 5 and len(moving) >= 5,
        })
    return sorted(out, key=lambda r: (r["auc"] is None, -(r["auc"] or 0)))


def verdict(rows: list[dict], noun: str) -> str:
    ready = [r for r in rows if r["enough"]]
    if len(ready) < 2:
        return f"Sin datos suficientes para elegir {noun}: hacen falta 5 grabaciones en reposo y 5 con movimiento en cada opción."
    best, second = ready[0], ready[1]
    if best["auc"] < 0.7:
        return "Ninguna opción separa bien el movimiento del reposo con los datos actuales."
    if best["auc"] - second["auc"] < 0.08:
        return f"{best['name']} y {second['name']} rinden de forma parecida: la diferencia no es concluyente."
    return f"{best['name']} separa mejor el movimiento en tus grabaciones ({best['auc']:.2f} frente a {second['auc']:.2f})."
