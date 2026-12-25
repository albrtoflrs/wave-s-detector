import json
import random

import pytest

from wavevision.evaluation import bench, metrics
from wavevision.ml import trainer
from wavevision.ml.models import KINDS, fit, predict_proba


def blobs(per_class=10, windows=3, gap=4.0, classes=("a", "b"), seed=0):
    rng = random.Random(seed)
    data, groups, gid = [], {}, 0
    for c, label in enumerate(classes):
        for _ in range(per_class):
            gid += 1
            groups[gid] = label
            shift = rng.gauss(0, 0.5)
            data += [(gid, label, {"u": c * gap + shift + rng.gauss(0, 0.3), "v": rng.gauss(0, 1)}) for _ in range(windows)]
    return data, groups


@pytest.mark.parametrize("kind", [k for k in KINDS if k != "mayoria"])
def test_models_learn_and_survive_json(kind):
    data, _ = blobs(classes=("a", "b", "c"))
    model = json.loads(json.dumps(fit(kind, [x for *_, x in data], [y for _, y, _ in data])))
    hits = 0
    for _, y, x in data:
        p = predict_proba(model, x)
        assert sum(p.values()) == pytest.approx(1, abs=0.01)
        hits += max(p, key=p.get) == y
    assert hits / len(data) > (0.6 if kind == "umbral" else 0.95)


def test_missing_feature_gives_no_answer():
    data, _ = blobs()
    model = fit("knn", [x for *_, x in data], [y for _, y, _ in data])
    assert predict_proba(model, {"u": 1.0}) is None


def test_folds_never_split_a_recording():
    _, groups = blobs(per_class=7)
    folds = trainer._folds(groups, 5, 1)
    seen = [g for f in folds for g in f]
    assert sorted(seen) == sorted(groups) and len(seen) == len(set(seen))


def test_leak_is_not_rewarded():
    """Cada grabación tiene una firma propia sin relación con su etiqueta: el resultado debe rondar el azar."""
    rng = random.Random(2)
    data, groups = [], {}
    for g in range(40):
        groups[g] = "a" if g % 2 else "b"
        mark = rng.random() * 100
        data += [(g, groups[g], {"firma": mark + rng.random() * 0.01}) for _ in range(6)]
    result = trainer.cross_validate("knn", data, groups, ["firma"])
    assert result["n"] == 40 and result["balanced_accuracy"] < 0.75


def test_train_separable_and_noise():
    good = trainer.train(*blobs())["report"]
    assert good["score"] > 0.9 and good["separability"][0]["separable"] and good["beats_reference"]
    bad = trainer.train(*blobs(gap=0.0, per_class=12))["report"]
    assert not any(p["separable"] for p in bad["separability"])
    assert any("posición" in t for t in bad["tips"])


def test_train_refuses_small_samples():
    with pytest.raises(trainer.NotEnoughData):
        trainer.train(*blobs(per_class=4))
    with pytest.raises(trainer.NotEnoughData):
        trainer.train(*blobs(classes=("a",)))


def test_merge_confused_classes():
    r = {"classes": ["p1", "p2", "p3"], "confusion": [[5, 5, 0], [5, 5, 0], [0, 0, 10]]}
    assert trainer.merge_classes(r) == [["p1", "p2"], ["p3"]]


def test_metrics():
    m = metrics.classification(["m", "m", "m", "r", "r"], ["m", "m", "r", "r", "m"], ["m", "r"])
    assert m["confusion"] == [[2, 1], [1, 1]] and m["accuracy"]["value"] == 0.6
    assert m["per_class"]["m"]["specificity"]["value"] == 0.5
    low, high = metrics.wilson(10, 10)
    assert 0.7 < low < 0.75 and high == 1.0
    assert metrics.rate_per_hour(0, 3600)["upper95"] == pytest.approx(3.0, abs=0.1)


def motion_result(tp, fn, tn, fp, seconds=600):
    truth = ["movimiento"] * (tp + fn) + ["reposo"] * (tn + fp)
    guess = ["movimiento"] * tp + ["reposo"] * fn + ["reposo"] * tn + ["movimiento"] * fp
    r = metrics.classification(truth, guess, ["movimiento", "reposo"])
    r["false_per_hour"] = metrics.rate_per_hour(fp, seconds)
    r["latency_s"] = {"mean": 12, "max": 20, "n": tp}
    return r


def test_motion_gate():
    assert not bench.motion_gate(None)["passed"]
    assert not bench.motion_gate(motion_result(3, 0, 3, 0))["passed"]  # perfecto, pero con 3 ensayos
    assert not bench.motion_gate(motion_result(7, 5, 12, 0))["passed"]
    ok = bench.motion_gate(motion_result(11, 1, 12, 0))
    assert ok["passed"]
    assert not ok["goals"]["latency_s"] and not ok["goals"]["false_per_hour"]  # metas no cumplidas, y se dice


def test_class_gate():
    names = ["a", "b", "c"]
    truth = [n for n in names for _ in range(8)]
    r = metrics.classification(truth, truth, names)
    assert bench.class_gate(r, 2)["strict"] and not bench.class_gate(r, 1)["strict"]
    assert not bench.class_gate(metrics.classification(truth, ["a"] * 24, names), 2)["passed"]


def test_signature_changes_with_configuration():
    assert bench.signature({"a": 1}, None, 0.5) != bench.signature({"a": 1}, None, 0.6)
