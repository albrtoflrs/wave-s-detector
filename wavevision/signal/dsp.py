"""Técnicas de procesamiento de señal en Python puro (sin NumPy, para que funcione en cualquier Termux)."""

from __future__ import annotations

import math


def mean(x):
    return math.fsum(x) / len(x)


def variance(x):
    m = mean(x)
    return math.fsum((v - m) ** 2 for v in x) / len(x)


def std(x):
    return math.sqrt(variance(x))


def median(x):
    s = sorted(x)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def mad(x):
    m = median(x)
    return median([abs(v - m) for v in x])


def iqr(x):
    s = sorted(x)

    def at(p):
        pos = (len(s) - 1) * p
        low = int(pos)
        high = min(low + 1, len(s) - 1)
        return s[low] + (s[high] - s[low]) * (pos - low)

    return at(0.75) - at(0.25)


def moving_average(x, width=5):
    out, acc = [], 0.0
    for i, v in enumerate(x):
        acc += v
        if i >= width:
            acc -= x[i - width]
        out.append(acc / min(i + 1, width))
    return out


def ema(x, alpha=0.3):
    out = []
    for v in x:
        out.append(v if not out else out[-1] + alpha * (v - out[-1]))
    return out


def median_filter(x, width=5):
    return [median(x[max(0, i - width + 1): i + 1]) for i in range(len(x))]


def hampel(x, width=5, n_sigma=3.0, floor=0.5):
    """Sustituye valores atípicos aislados por la mediana local (ventana centrada)."""
    out = list(x)
    half = width // 2
    for i in range(len(x)):
        window = x[max(0, i - half): i + half + 1]
        m = median(window)
        limit = n_sigma * max(1.4826 * median([abs(v - m) for v in window]), floor)
        if abs(x[i] - m) > limit:
            out[i] = m
    return out


def kalman(x, process_var=0.05, measure_var=1.0):
    """Kalman escalar con modelo de paseo aleatorio: suaviza el nivel, no estima posiciones."""
    if not x:
        return []
    est, p, out = x[0], 1.0, []
    for v in x:
        p += process_var
        gain = p / (p + measure_var)
        est += gain * (v - est)
        p *= 1 - gain
        out.append(est)
    return out


def rolling_std(x, width=8):
    return [std(x[max(0, i - width + 1): i + 1]) for i in range(len(x))]


def slope(t, x):
    mt, mx = mean(t), mean(x)
    den = math.fsum((a - mt) ** 2 for a in t)
    return math.fsum((a - mt) * (b - mx) for a, b in zip(t, x)) / den if den else 0.0


def entropy(x):
    counts = {}
    for v in x:
        counts[v] = counts.get(v, 0) + 1
    n = len(x)
    return -math.fsum(c / n * math.log2(c / n) for c in counts.values())


def cusum(x, target, drift=0.5):
    """Suma acumulada bilateral: detecta cambios sostenidos de nivel."""
    up = down = peak = 0.0
    for v in x:
        up = max(0.0, up + v - target - drift)
        down = max(0.0, down + target - v - drift)
        peak = max(peak, up, down)
    return peak


SPECTRAL_MIN_HZ = 4.0


def spectral_support(update_hz) -> dict:
    """El movimiento humano a 2,4–5 GHz produce variaciones de varios Hz o decenas de Hz."""
    if not update_hz:
        return {"allowed": False, "reason": "Todavía no se conoce el ritmo real de actualización."}
    nyquist = update_hz / 2
    if update_hz < SPECTRAL_MIN_HZ:
        return {
            "allowed": False, "nyquist_hz": round(nyquist, 3),
            "reason": f"La señal se actualiza a unas {update_hz:.2f} Hz: solo se pueden observar "
                      f"variaciones por debajo de {nyquist:.2f} Hz. FFT, wavelets y Doppler no aportarían información real.",
        }
    return {"allowed": True, "nyquist_hz": round(nyquist, 3), "reason": "Ritmo suficiente para un espectro básico."}


def spectrum(x, rate_hz):
    """DFT directa con ventana de Hann. Solo se llama si spectral_support lo permite."""
    n = len(x)
    if n < 8:
        return []
    m = mean(x)
    w = [(v - m) * (0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1))) for i, v in enumerate(x)]
    out = []
    for k in range(1, n // 2 + 1):
        re = math.fsum(v * math.cos(2 * math.pi * k * i / n) for i, v in enumerate(w))
        im = math.fsum(v * math.sin(2 * math.pi * k * i / n) for i, v in enumerate(w))
        out.append((k * rate_hz / n, math.hypot(re, im) / n))
    return out


FILTERS = {
    "sin_filtro": ("Sin filtro", list),
    "media_movil": ("Media móvil", moving_average),
    "ema": ("Media exponencial", ema),
    "mediana": ("Mediana", median_filter),
    "hampel": ("Hampel", hampel),
    "kalman": ("Kalman 1D", kalman),
}


def compare_filters(x) -> list[dict]:
    """Ruido residual (salto típico entre muestras) que deja cada filtro sobre la misma señal."""
    out = []
    for key, (label, fn) in FILTERS.items():
        y = fn(x)
        jitter = mean([abs(b - a) for a, b in zip(y, y[1:])]) if len(y) > 1 else 0.0
        out.append({"id": key, "label": label, "values": [round(v, 2) for v in y], "jitter": round(jitter, 3)})
    return out
