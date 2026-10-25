"""校验静态校准：有限样本阶数、非负分数、经验覆盖率与逐 horizon 独立性。"""

import numpy as np

from backend.services import calibration


def test_quantile_order_finite_sample_rule():
    assert calibration.quantile_order(9, 0.10) == 9  # ceil(10*0.9)
    assert calibration.quantile_order(8, 0.10) is None  # ceil(9*0.9)=9 > 8，样本不足
    assert calibration.quantile_order(100, 0.10) == 91  # ceil(101*0.9)
    assert calibration.quantile_order(1000, 0.10) == 901


def test_conformal_scores_are_non_negative():
    lower = np.array([[-1.0, 0.0]])
    upper = np.array([[1.0, 0.5]])
    y = np.array([[0.2, 3.0]])
    s = calibration.conformal_scores(lower, upper, y)
    assert s.shape == lower.shape
    assert (s >= 0).all()
    assert s[0, 0] == 0.0
    assert s[0, 1] == 2.5


def test_calibration_recovers_nominal_coverage():
    rng = np.random.default_rng(0)
    h = 1
    y_cal = rng.normal(size=(2000, h))
    lo = np.full_like(y_cal, -0.5)
    hi = np.full_like(y_cal, 0.5)
    scores = calibration.conformal_scores(lo, hi, y_cal)

    fitted = calibration.fit_thresholds(scores, alpha=0.10, min_samples=100)
    assert fitted["sufficient"][0]
    q = fitted["q"][0]
    assert q >= 0

    y_test = rng.normal(size=(5000, h))
    lo_t, hi_t = calibration.expand(np.full_like(y_test, -0.5), np.full_like(y_test, 0.5), fitted["q"])
    coverage = ((y_test >= lo_t) & (y_test <= hi_t)).mean()
    assert 0.87 <= coverage <= 0.93, f"校准后覆盖率 {coverage:.3f} 偏离 0.90"


def test_thresholds_are_per_horizon():
    rng = np.random.default_rng(1)
    small = np.abs(rng.normal(scale=0.1, size=(500, 1)))
    large = np.abs(rng.normal(scale=5.0, size=(500, 1)))
    scores = np.hstack([small, large])
    fitted = calibration.fit_thresholds(scores, alpha=0.10, min_samples=100)
    assert fitted["q"][1] > fitted["q"][0] * 5


def test_insufficient_samples_are_flagged():
    scores = np.full((8, 2), 0.5)
    fitted = calibration.fit_thresholds(scores, alpha=0.10, min_samples=100)
    assert not fitted["sufficient"].any()
    assert np.isnan(fitted["q"]).all()
    assert not fitted["enough_for_stable"].any()


def test_expand_is_monotone_and_ignores_nan():
    lo = np.array([[0.0, 1.0]])
    hi = np.array([[2.0, 3.0]])
    q = np.array([0.5, np.nan])
    lo2, hi2 = calibration.expand(lo, hi, q)
    assert lo2[0, 0] == -0.5 and hi2[0, 0] == 2.5
    assert lo2[0, 1] == 1.0 and hi2[0, 1] == 3.0
