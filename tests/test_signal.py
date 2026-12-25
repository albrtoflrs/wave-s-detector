import math

import pytest

from tests import synth
from wavevision.signal import dsp
from wavevision.signal.features import adaptive_window, recording_windows, window_features


def test_statistics():
    x = [1, 2, 3, 4, 100]
    assert dsp.median(x) == 3 and dsp.mad(x) == 1 and dsp.iqr(x) == 2
    assert dsp.std([2, 4]) == 1 and dsp.entropy([1, 1, 2, 2]) == 1
    assert dsp.slope([0, 1, 2], [0, 2, 4]) == pytest.approx(2)


def test_filters_keep_length_and_reduce_noise():
    x = [float(s.rssi) for s in synth.samples("movimiento", 120, seed=3)]
    rows = {r["id"]: r for r in dsp.compare_filters(x)}
    assert all(len(r["values"]) == len(x) for r in rows.values())
    assert rows["kalman"]["jitter"] < rows["sin_filtro"]["jitter"]


def test_hampel_removes_isolated_spike():
    assert dsp.hampel([-50, -50, -50, -80, -50, -50, -50])[3] == -50


def test_spectrum_is_refused_when_signal_is_slow():
    assert not dsp.spectral_support(1 / 3)["allowed"] and not dsp.spectral_support(None)["allowed"]
    assert dsp.spectral_support(10)["allowed"]


def test_spectrum_finds_known_tone():
    rate = 10.0
    x = [math.sin(2 * math.pi * 1.25 * i / rate) for i in range(64)]
    assert max(dsp.spectrum(x, rate), key=lambda b: b[1])[0] == pytest.approx(1.25, abs=0.16)


def test_features_need_enough_updates():
    assert window_features(synth.samples("reposo", 6), 3.0) is None
    f = window_features(synth.samples("movimiento", 30, seed=1), 3.0)
    assert f["desv"] > 1 and f["rango"] >= f["iqr"]


def test_window_grows_with_slow_refresh():
    assert adaptive_window(15, 3) == 15 and adaptive_window(15, 6) == 30 and adaptive_window(15, None) == 15


def test_recording_windows_stay_inside():
    w = recording_windows(synth.samples("reposo", 30), 15, period_s=3.0)
    assert len(w) == 3 and all(15 <= r["t"] <= 31 for r in w)
