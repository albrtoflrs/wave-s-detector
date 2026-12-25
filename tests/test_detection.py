import pytest

from tests import synth
from wavevision.detection import levels, states
from wavevision.detection.baseline import AdaptiveLevel, anomaly_score, build_baseline
from wavevision.detection.pipeline import Pipeline
from wavevision.evaluation.bench import replay
from wavevision.signal.features import recording_windows
from wavevision.tracking.hmm import ZoneFilter


@pytest.fixture
def baseline():
    rows = [w["features"] for w in recording_windows(synth.samples("reposo", 300, seed=9), 15, 3, 3.0)]
    return build_baseline(rows, 15.0, 3.0, "5")


def test_baseline_needs_data():
    assert build_baseline([], 15, 3) is None


def test_quiet_signal_never_becomes_a_person(baseline):
    line = replay(synth.samples("reposo", 600, seed=4), Pipeline(baseline), 15)
    assert not any(r["moving"] for r in line)
    assert {r["state"] for r in line} <= {states.STARTING, states.STABLE}


def test_perturbation_is_not_called_motion_without_validation(baseline):
    line = replay(synth.samples("movimiento", 60, seed=4), Pipeline(baseline), 15)
    seen = {r["state"] for r in line}
    assert states.PERTURBATION in seen and not seen & states.MOTION_STATES


def test_motion_label_needs_gate(baseline):
    line = replay(synth.samples("movimiento", 60, seed=4), Pipeline(baseline, gates={"movimiento": {"passed": True}}), 15)
    assert states.MOTION in {r["state"] for r in line}
    assert all(r["zone"] is None for r in line)


def test_uncalibrated_never_detects():
    line = replay(synth.samples("movimiento", 60, seed=4), Pipeline(None), 15)
    assert {r["state"] for r in line} <= {states.STARTING, states.STABLE, states.UNSTABLE}


def test_other_band_is_refused(baseline):
    p = Pipeline(baseline)
    out = p.step(100, {"xiaomi": synth.samples("movimiento", 30, freq=2437)}, "buena", "2.4")
    assert out["state"] == states.UNSTABLE and "2.4" in out["note"] and out["score"] is None


def test_sustained_level_change_is_indeterminate(baseline):
    line = replay(synth.samples("reposo", 120, seed=5, level=-65), Pipeline(baseline), 15)
    assert line[-1]["state"] == states.INDETERMINATE


def test_adaptive_level_follows_drift_but_not_people():
    a = AdaptiveLevel(-55.0)
    for t in range(0, 3600, 1):
        a.update(t, -54.5, 0.3, False)
    assert -55 < a.level <= -54.5
    before = a.level
    for t in range(3600, 7200):
        a.update(t, -60, 0.3, False)  # salto grande: una persona o un mueble, no deriva
    assert a.level == before
    for t in range(7200, 9000):
        a.update(t, before + 0.4, 2.0, True)
    assert a.level == before


def test_adaptive_level_has_bounded_drift():
    a = AdaptiveLevel(-55.0)
    for t in range(0, 200_000, 5):
        a.update(t, a.level + 0.9, 0.2, False)
    assert a.level <= -52.0


def test_hysteresis_confirms_holds_and_cools_down():
    h = states.Hysteresis(1.0, 0.7, confirm_s=1, hold_s=5, cooldown_s=4)
    assert not h.step(0, 2) and h.step(1, 2)
    assert h.step(4, 0.8) and h.step(8, 0.1) and not h.step(9, 0.1)
    assert not h.step(10, 2) and not h.step(12, 2)  # enfriamiento
    assert not h.step(13, 2) and h.step(14, 2)


def test_no_signal(baseline):
    p = Pipeline(baseline)
    assert p.step(0, {}, "sin_datos")["state"] == states.STARTING
    assert p.step(20, {}, "sin_datos")["state"] == states.NO_SIGNAL


def test_levels_are_capped():
    good = {"movimiento": {"passed": True}, "zona": {"passed": True, "strict": True}}
    assert levels.allowed_level(False, True, good) == 0
    assert levels.allowed_level(True, False, good) == 1
    assert levels.allowed_level(True, True, {}) == 2
    assert levels.allowed_level(True, True, {"movimiento": {"passed": True}}) == 3
    assert levels.allowed_level(True, True, {"zona": {"passed": True}}) == 2  # la zona exige movimiento validado
    assert levels.allowed_level(True, True, good) == levels.HARD_LIMIT == 5
    assert levels.current_level(states.STABLE, 5) == 1
    assert levels.current_level(states.PERTURBATION, 5) == 2
    assert levels.current_level(states.MOTION, 5) == 3
    assert levels.current_level(states.ZONE, 4) == 4


def test_zone_filter_smooths_single_outlier():
    f = ZoneFilter(["a", "b"])
    for _ in range(5):
        f.step({"a": 0.9, "b": 0.1})
    out = f.step({"a": 0.3, "b": 0.7})
    assert out["a"] > out["b"] and sum(out.values()) == pytest.approx(1)


def test_score_scale(baseline):
    quiet = recording_windows(synth.samples("reposo", 60, seed=1), 15, period_s=3.0)[0]["features"]
    assert anomaly_score(quiet, baseline) <= 1.2
