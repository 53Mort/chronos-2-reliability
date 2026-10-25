import numpy as np
import pandas as pd
import pytest

from backend.services import calibration_v2


def test_target_hours_maps_origin_to_target():
    ts = pd.Series(pd.date_range("2020-01-01", periods=10, freq="h"))
    hours = calibration_v2.target_hours(ts, [0, 3], 2)
    assert hours.shape == (2, 2)
    assert hours[0].tolist() == [1, 2]
    assert hours[1].tolist() == [4, 5]


def test_fit_phase_uses_bucket_quantile():
    n, horizon = 480, 2
    hours = np.zeros((n, horizon), dtype=int)
    hours[:, 0] = np.arange(n) % 24
    hours[:, 1] = (np.arange(n) + 1) % 24
    scores = np.zeros((n, horizon))
    for h in range(horizon):
        scores[hours[:, h] == 1, h] = 5.0

    fitted = calibration_v2.fit_phase_thresholds(scores, hours, alpha=0.10, min_samples=10)
    assert fitted["q"][0][1] == pytest.approx(5.0)
    assert fitted["q"][0][12] == pytest.approx(0.0)
    assert (fitted["n_cal"][0] == 20).all()


def test_expand_phase_applies_per_point():
    lower = np.zeros((2, 2))
    upper = np.ones((2, 2))
    hours = np.array([[1, 2], [3, 1]])
    q = np.zeros((2, 24))
    q[0, 1], q[0, 2], q[0, 3] = 0.5, 0.2, 0.4
    q[1, 1], q[1, 2], q[1, 3] = 0.1, 0.3, 0.7

    lo, hi = calibration_v2.expand_phase(lower, upper, hours, q)
    assert lo[0].tolist() == [-0.5, -0.3]
    assert hi[0].tolist() == [1.5, 1.3]
    assert lo[1].tolist() == [-0.4, -0.1]


def test_fallback_when_bucket_too_small():
    n, horizon = 30, 1
    hours = (np.arange(n) % 24).reshape(-1, 1)
    scores = np.full((n, horizon), 2.0)

    fitted = calibration_v2.fit_phase_thresholds(scores, hours, alpha=0.10, min_samples=100)
    assert fitted["used_fallback"].all()
    assert np.allclose(fitted["q"], 2.0)


def test_shape_mismatch_rejected():
    with pytest.raises(ValueError):
        calibration_v2.fit_phase_thresholds(np.zeros((5, 2)), np.zeros((4, 2), dtype=int))
