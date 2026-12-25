"""Clasificadores ligeros en Python puro, serializables a JSON.

Se evitan scikit-learn y TensorFlow porque con decenas de grabaciones y una docena de
características no aportan precisión y complican la instalación en Termux.
"""

from __future__ import annotations

import math
import random

KINDS = {
    "mayoria": "Referencia (clase mayoritaria)",
    "umbral": "Umbral de una característica",
    "logistica": "Regresión logística",
    "gaussiana": "Bayes gaussiano",
    "knn": "K vecinos",
    "arbol": "Árbol de decisión",
    "bosque": "Bosque aleatorio",
}


def common_features(rows: list[dict]) -> list[str]:
    names = set(rows[0])
    for row in rows[1:]:
        names &= set(row)
    return sorted(names)


def _softmax(z):
    top = max(z)
    e = [math.exp(v - top) for v in z]
    total = sum(e)
    return [v / total for v in e]


def _class_weights(y, k):
    counts = [max(1, y.count(c)) for c in range(k)]
    return [len(y) / (k * c) for c in counts]


# -- árbol ---------------------------------------------------------------
def _leaf(rows, y, w, k):
    totals = [0.0] * k
    for i in rows:
        totals[y[i]] += w[i]
    s = sum(totals) or 1.0
    return [round(v / s, 4) for v in totals]


def _grow(X, y, w, rows, k, depth, min_leaf, n_try, rng):
    leaf = _leaf(rows, y, w, k)
    if depth == 0 or len(rows) < 2 * min_leaf or max(leaf) > 0.999:
        return leaf
    d = len(X[0])
    candidates = range(d) if n_try >= d else rng.sample(range(d), n_try)
    best = None
    for f in candidates:
        order = sorted(rows, key=lambda i: X[i][f])
        left, right = [0.0] * k, [0.0] * k
        for i in order:
            right[y[i]] += w[i]
        wl, wr = 0.0, sum(right)
        total = wr
        for pos in range(len(order) - 1):
            i = order[pos]
            left[y[i]] += w[i]
            right[y[i]] -= w[i]
            wl += w[i]
            wr -= w[i]
            if pos + 1 < min_leaf or len(order) - pos - 1 < min_leaf:
                continue
            a, b = X[i][f], X[order[pos + 1]][f]
            if b - a < 1e-9:
                continue
            impurity = (wl - sum(v * v for v in left) / wl + wr - sum(v * v for v in right) / max(wr, 1e-9)) / total
            if best is None or impurity < best[0] - 1e-12:
                best = (impurity, f, (a + b) / 2, order[: pos + 1], order[pos + 1:])
    if best is None:
        return leaf
    _, f, cut, low, high = best
    args = (k, depth - 1, min_leaf, n_try, rng)
    return {"f": f, "c": round(cut, 5), "l": _grow(X, y, w, low, *args), "r": _grow(X, y, w, high, *args)}


def _walk(node, x):
    while isinstance(node, dict):
        node = node["l"] if x[node["f"]] <= node["c"] else node["r"]
    return node


# -- entrenamiento -------------------------------------------------------
def fit(kind: str, rows: list[dict], labels: list[str], seed: int = 7, features=None) -> dict:
    classes = sorted(set(labels))
    names = features or common_features(rows)
    raw = [[float(row[n]) for n in names] for row in rows]
    n, d, k = len(raw), len(names), len(classes)
    mu = [math.fsum(r[j] for r in raw) / n for j in range(d)]
    sd = [math.sqrt(math.fsum((r[j] - mu[j]) ** 2 for r in raw) / n) or 1.0 for j in range(d)]
    X = [[(r[j] - mu[j]) / sd[j] for j in range(d)] for r in raw]
    y = [classes.index(v) for v in labels]
    cw = _class_weights(y, k)
    w = [cw[c] for c in y]
    rng = random.Random(seed)
    model = {"kind": kind, "classes": classes, "features": names, "mean": mu, "scale": sd}

    if kind == "mayoria":
        model["prior"] = [y.count(c) / n for c in range(k)]
    elif kind == "umbral":
        model["trees"] = [_grow(X, y, w, list(range(n)), k, 1, max(2, n // 20), d, rng)]
    elif kind == "arbol":
        model["trees"] = [_grow(X, y, w, list(range(n)), k, 4, max(3, n // 40), d, rng)]
    elif kind == "bosque":
        by_class = [[i for i in range(n) if y[i] == c] for c in range(k)]
        per = max(4, min(120, n // k))
        n_try = max(2, round(math.sqrt(d)))
        ones = [1.0] * n
        model["trees"] = [
            _grow(X, y, ones, [rng.choice(g) for g in by_class for _ in range(per)], k, 5, 3, n_try, rng)
            for _ in range(25)
        ]
    elif kind == "gaussiana":
        model["stats"] = []
        for c in range(k):
            sub = [X[i] for i in range(n) if y[i] == c]
            means = [math.fsum(r[j] for r in sub) / len(sub) for j in range(d)]
            var = [math.fsum((r[j] - means[j]) ** 2 for r in sub) / len(sub) + 0.05 for j in range(d)]
            model["stats"].append([means, var])
    elif kind == "knn":
        keep = list(range(n))
        if n > 400:
            keep = sorted(rng.sample(keep, 400))
        model["X"] = [[round(v, 3) for v in X[i]] for i in keep]
        model["y"] = [y[i] for i in keep]
        model["k"] = max(3, min(9, int(math.sqrt(len(keep))) | 1))
        model["cw"] = cw
    elif kind == "logistica":
        W = [[0.0] * (d + 1) for _ in range(k)]
        total, rate, l2 = sum(w), 0.5, 0.01
        for _ in range(250):
            grad = [[0.0] * (d + 1) for _ in range(k)]
            for x, c, wi in zip(X, y, w):
                p = _softmax([sum(a * b for a, b in zip(row, x)) + row[d] for row in W])
                for j in range(k):
                    e = (p[j] - (j == c)) * wi
                    g = grad[j]
                    for m in range(d):
                        g[m] += e * x[m]
                    g[d] += e
            for j in range(k):
                for m in range(d + 1):
                    W[j][m] -= rate * (grad[j][m] / total + (l2 * W[j][m] if m < d else 0.0))
        model["W"] = W
    else:
        raise ValueError(f"Modelo desconocido: {kind}")
    return model


def predict_proba(model: dict, row: dict) -> dict | None:
    """Probabilidades por clase, o None si falta alguna característica con la que se entrenó."""
    try:
        x = [(float(row[n]) - m) / s for n, m, s in zip(model["features"], model["mean"], model["scale"])]
    except (KeyError, TypeError):
        return None
    kind, k = model["kind"], len(model["classes"])
    if kind == "mayoria":
        p = model["prior"]
    elif "trees" in model:
        votes = [_walk(t, x) for t in model["trees"]]
        p = [sum(v[c] for v in votes) / len(votes) for c in range(k)]
    elif kind == "gaussiana":
        logs = [-0.5 * sum((v - m) ** 2 / s + math.log(s) for v, m, s in zip(x, means, var))
                for means, var in model["stats"]]
        p = _softmax(logs)
    elif kind == "knn":
        near = sorted((sum((a - b) ** 2 for a, b in zip(x, r)), c) for r, c in zip(model["X"], model["y"]))[: model["k"]]
        votes = [0.0] * k
        for dist, c in near:
            votes[c] += model["cw"][c] / (0.1 + math.sqrt(dist))
        s = sum(votes)
        p = [v / s for v in votes]
    else:
        d = len(x)
        p = _softmax([sum(a * b for a, b in zip(r, x)) + r[d] for r in model["W"]])
    return dict(zip(model["classes"], p))
