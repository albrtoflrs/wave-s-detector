"""Entrenamiento con validación por grabaciones completas, separabilidad y curvas de aprendizaje."""

from __future__ import annotations

import random

from ..evaluation.metrics import classification
from ..signal.dsp import mean, median
from .models import KINDS, common_features, fit, predict_proba

MIN_RECORDINGS = 5
STAGES = (5, 10, 20, 30, 50)


class NotEnoughData(ValueError):
    pass


def _folds(groups: dict, k: int, seed: int) -> list[set]:
    """Reparte grabaciones completas en k bloques, equilibrando clases."""
    rng = random.Random(seed)
    folds = [set() for _ in range(k)]
    offset = 0
    for label in sorted(set(groups.values())):
        ids = [g for g, v in groups.items() if v == label]
        rng.shuffle(ids)
        for i, g in enumerate(ids):
            folds[(i + offset) % k].add(g)
        offset += len(ids)
    return folds


def cross_validate(kind, data, groups, features, k=5, seed=11, folds=None) -> dict | None:
    """data: lista de (grabación, etiqueta, características). Ninguna grabación se reparte entre bloques."""
    folds = folds or _folds(groups, k, seed)
    truth, guess, classes = [], [], sorted(set(groups.values()))
    for held in folds:
        train = [(x, y) for g, y, x in data if g not in held]
        if not held or len({y for _, y in train}) < len(classes):
            continue
        model = fit(kind, [x for x, _ in train], [y for _, y in train], features=features)
        per_group: dict = {}
        for g, _, x in data:
            if g in held:
                per_group.setdefault(g, []).append(predict_proba(model, x))
        for g, probas in per_group.items():
            truth.append(groups[g])
            guess.append(max(classes, key=lambda c: mean([p[c] for p in probas])))
    return classification(truth, guess, classes) if truth else None


def separability(data, groups, features, permutations=400, seed=5) -> list[dict]:
    """¿Se diferencian las categorías? AUC por característica con prueba de permutación.

    Trabaja con un valor por grabación (mediana de sus ventanas) y corrige por comparaciones
    múltiples (Benjamini-Hochberg).
    """
    rng = random.Random(seed)
    rows: dict = {}
    for g, _, x in data:
        rows.setdefault(g, []).append(x)
    summary = {g: {f: median([x[f] for x in xs]) for f in features} for g, xs in rows.items()}
    classes = sorted(set(groups.values()))
    tests = []

    def auc(a, b):
        wins = sum((x > y) + 0.5 * (x == y) for x in a for y in b)
        return wins / (len(a) * len(b))

    for i, ca in enumerate(classes):
        for cb in classes[i + 1:]:
            ga = [g for g in summary if groups[g] == ca]
            gb = [g for g in summary if groups[g] == cb]
            if len(ga) < 3 or len(gb) < 3:
                continue
            for f in features:
                a, b = [summary[g][f] for g in ga], [summary[g][f] for g in gb]
                observed = auc(a, b)
                pool, extreme = a + b, 0
                for _ in range(permutations):
                    rng.shuffle(pool)
                    extreme += abs(auc(pool[: len(a)], pool[len(a):]) - 0.5) >= abs(observed - 0.5) - 1e-12
                tests.append({"a": ca, "b": cb, "feature": f, "auc": max(observed, 1 - observed),
                              "p": (extreme + 1) / (permutations + 1)})
    tests.sort(key=lambda r: r["p"])
    q = 1.0
    for rank in range(len(tests), 0, -1):
        q = min(q, tests[rank - 1]["p"] * len(tests) / rank)
        tests[rank - 1]["q"] = q
    pairs: dict = {}
    for r in sorted(tests, key=lambda r: (r["q"], -r["auc"])):
        pairs.setdefault((r["a"], r["b"]), r)
    return [{**r, "auc": round(r["auc"], 3), "p": round(r["p"], 4), "q": round(r["q"], 4),
             "separable": r["q"] < 0.05 and r["auc"] >= 0.75} for r in pairs.values()]


def merge_classes(result: dict, minimum=0.6) -> list[list[str]]:
    """Agrupa las clases que más se confunden hasta que cada grupo se reconoce con cierta fiabilidad."""
    groups = [[c] for c in result["classes"]]
    matrix = [list(row) for row in result["confusion"]]
    while len(groups) > 1:
        recall = [row[i] / sum(row) if sum(row) else 0.0 for i, row in enumerate(matrix)]
        worst = min(range(len(groups)), key=recall.__getitem__)
        if recall[worst] >= minimum:
            break
        others = [i for i in range(len(groups)) if i != worst]
        partner = max(others, key=lambda i: matrix[worst][i] + matrix[i][worst])
        a, b = sorted((worst, partner))
        for row in matrix:
            row[a] += row.pop(b)
        gone = matrix.pop(b)
        matrix[a] = [x + y for x, y in zip(matrix[a], gone)]
        groups[a] += groups.pop(b)
    return groups


def learning_curve(kind, data, groups, features, seed=3) -> list[dict]:
    counts: dict = {}
    for label in groups.values():
        counts[label] = counts.get(label, 0) + 1
    smallest, rng, out = min(counts.values()), random.Random(seed), []
    sizes = [n for n in (4, 6, 8, 12, 16, 20, 30, 40, 50) if n < smallest] + [smallest]
    for size in sizes:
        scores = []
        for _ in range(1 if size == smallest else 3):
            keep = set()
            for label in counts:
                ids = [g for g, v in groups.items() if v == label]
                keep.update(rng.sample(ids, min(size, len(ids))))
            result = cross_validate(kind, [r for r in data if r[0] in keep],
                                    {g: v for g, v in groups.items() if g in keep}, features, k=min(4, size))
            if result:
                scores.append(result["balanced_accuracy"])
        if scores:
            out.append({"n": size, "score": round(mean(scores), 3)})
    return out


def recommend(counts: dict, pairs: list[dict], curve: list[dict], score: float, chance: float) -> list[str]:
    tips = []
    smallest = min(counts, key=counts.get)
    if counts[smallest] < 10:
        tips.append(f"La categoría «{smallest}» es la que menos ejemplos tiene ({counts[smallest]}). Llega a 10 antes de sacar conclusiones.")
    blurred = [f"{p['a']} / {p['b']}" for p in pairs if not p["separable"]]
    if pairs and len(blurred) == len(pairs):
        if min(counts.values()) >= 10:
            tips.append("Ninguna pareja de categorías se distingue con 10 o más ejemplos. Repetir más no lo arreglará: prueba otra posición del Xiaomi u otra banda.")
        else:
            tips.append("Todavía no se aprecia diferencia entre categorías.")
        return tips
    if blurred:
        tips.append("No se distinguen todavía: " + "; ".join(blurred[:4]) + ". Considera fusionarlas.")
    if len(curve) >= 3:
        gain = curve[-1]["score"] - curve[-2]["score"]
        if gain > 0.03:
            nxt = next((s for s in STAGES if s > min(counts.values())), None)
            if nxt:
                tips.append(f"Añadir datos está mejorando el resultado: amplía a {nxt} repeticiones por categoría.")
        else:
            tips.append("La curva de aprendizaje se ha estancado: más repeticiones iguales aportarán poco.")
    if score > chance + 0.15:
        tips.append("Hay señal aprovechable. Haz ahora la prueba ciega: es lo único que puede validar la función.")
    return tips


def train(data, groups, days=None, kinds=None, progress=lambda f, m: None) -> dict:
    """Compara modelos y devuelve el elegido junto a un informe completo y honesto."""
    counts: dict = {}
    for label in groups.values():
        counts[label] = counts.get(label, 0) + 1
    if len(counts) < 2:
        raise NotEnoughData("Hacen falta grabaciones de al menos dos categorías distintas.")
    poor = [f"{c} ({n})" for c, n in counts.items() if n < MIN_RECORDINGS]
    if poor:
        raise NotEnoughData(f"Hacen falta al menos {MIN_RECORDINGS} grabaciones por categoría. Faltan en: {', '.join(poor)}.")
    features = common_features([x for _, _, x in data])
    kinds = list(kinds or KINDS)
    k = min(5, min(counts.values()))
    comparison = []
    for i, kind in enumerate(kinds):
        progress(0.05 + 0.5 * i / len(kinds), f"Comparando: {KINDS[kind]}")
        result = cross_validate(kind, data, groups, features, k=k)
        comparison.append({"kind": kind, "label": KINDS[kind], "score": result["balanced_accuracy"], "result": result})
    order = {kind: i for i, kind in enumerate(KINDS)}
    top = max(c["score"] for c in comparison)
    # Regla de parsimonia: el modelo más sencillo que quede a menos de 2 puntos del mejor.
    best = min((c for c in comparison if c["score"] >= top - 0.02), key=lambda c: order[c["kind"]])
    progress(0.6, "Midiendo separabilidad")
    pairs = separability(data, groups, features)
    progress(0.8, "Calculando curva de aprendizaje")
    curve = learning_curve(best["kind"], data, groups, features)

    by_day = None
    if days and len(set(days.values())) >= 2:
        folds = [{g for g in groups if days[g] == d} for d in sorted(set(days.values()))]
        by_day = cross_validate(best["kind"], data, groups, features, folds=folds)
    model = fit(best["kind"], [x for _, _, x in data], [y for _, y, _ in data], features=features)
    chance = 1 / len(counts)
    report = {
        "kind": best["kind"], "label": KINDS[best["kind"]], "counts": counts, "folds": k,
        "cv": best["result"], "score": best["score"], "chance": round(chance, 3),
        "comparison": [{x: c[x] for x in ("kind", "label", "score")} for c in comparison],
        "separability": pairs, "curve": curve, "by_day": by_day,
        "merged": merge_classes(best["result"]) if len(counts) > 2 else None,
        "tips": recommend(counts, pairs, curve, best["score"], chance),
        "beats_reference": best["score"] > chance + 0.1,
        "warning": "Validación cruzada sobre datos de entrenamiento: suele ser optimista. La prueba ciega es la medida válida.",
    }
    progress(1.0, "Terminado")
    return {"model": model, "report": report}
