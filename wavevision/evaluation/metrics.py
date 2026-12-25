"""Métricas con intervalos de confianza. La unidad independiente es la grabación, no la ventana."""

from __future__ import annotations

import math


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    if total == 0:
        return None
    p = hits / total
    den = 1 + z * z / total
    mid = (p + z * z / (2 * total)) / den
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def _ratio(hits, total):
    ci = wilson(hits, total)
    return {"value": round(hits / total, 4) if total else None, "hits": hits, "n": total,
            "ci95": [round(ci[0], 3), round(ci[1], 3)] if ci else None}


def classification(truth: list, predicted: list, classes: list | None = None) -> dict:
    classes = classes or sorted(set(truth) | set(predicted))
    index = {c: i for i, c in enumerate(classes)}
    matrix = [[0] * len(classes) for _ in classes]
    for t, p in zip(truth, predicted):
        matrix[index[t]][index[p]] += 1
    n = len(truth)
    per_class, recalls = {}, []
    for c, i in index.items():
        tp = matrix[i][i]
        support = sum(matrix[i])
        chosen = sum(row[i] for row in matrix)
        negatives = n - support
        recall = _ratio(tp, support)
        precision = _ratio(tp, chosen)
        r, p = recall["value"], precision["value"]
        per_class[c] = {
            "recall": recall, "precision": precision,
            "specificity": _ratio(negatives - (chosen - tp), negatives),
            "f1": round(2 * p * r / (p + r), 4) if p and r else (0.0 if support else None),
            "support": support,
        }
        if support:
            recalls.append(r)
    return {
        "n": n, "classes": classes, "confusion": matrix, "per_class": per_class,
        "accuracy": _ratio(sum(matrix[i][i] for i in range(len(classes))), n),
        "balanced_accuracy": round(sum(recalls) / len(recalls), 4) if recalls else None,
    }


def rate_per_hour(count: int, seconds: float) -> dict:
    """Tasa con cota superior de Poisson al 95 % (0 eventos → regla del tres)."""
    hours = seconds / 3600.0
    if hours <= 0:
        return {"value": None, "count": count, "hours": 0.0, "upper95": None}
    k = count + 1  # aproximación de Wilson-Hilferty al cuantil chi-cuadrado
    upper = k * (1 - 1 / (9 * k) + 1.645 / (3 * math.sqrt(k))) ** 3
    return {"value": round(count / hours, 2), "count": count, "hours": round(hours, 3),
            "upper95": round(upper / hours, 2)}
