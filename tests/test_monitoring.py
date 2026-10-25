"""校验 L1/L2 监测信号与 H1–H3 判定规则。"""

import numpy as np

from backend.services import hypotheses, monitoring


def _series(n=600, seed=0):
    rng = np.random.default_rng(seed)
    return 1.0 + 0.3 * rng.normal(size=n)


def test_drift_mean_shifts_distribution():
    y = _series()
    out = monitoring.drift_series(y, 300, "mean", mean_shift_sigma=1.5)
    sigma = float(np.std(y[:300], ddof=1))
    assert np.isclose(np.mean(out[300:]) - np.mean(y[300:]), 1.5 * sigma, rtol=1e-6)
    assert np.allclose(out[:300], y[:300])


def test_drift_variance_increases_spread():
    y = _series()
    out = monitoring.drift_series(y, 300, "variance", var_factor=2.0)
    assert np.std(out[300:]) > np.std(y[300:]) * 1.5
    assert np.allclose(out[:300], y[:300])


def test_l1_detects_mean_shift_at_injection():
    y = _series(seed=2)
    injected = monitoring.drift_series(y, 300, "mean", mean_shift_sigma=3.0)
    origins = list(range(24, len(y) - 24, 24))
    pos = next(i for i, o in enumerate(origins) if o >= 300)
    stats = monitoring.l1_statistics(injected, origins)
    thr = monitoring.l1_threshold(stats, slice(0, pos))
    hit = monitoring.first_exceedance(stats, thr, pos)
    assert hit is not None
    assert hit - pos <= 2


def test_l1_detects_variance_shift():
    """L1 必须能感知纯方差变化，否则「输入统计特征变化」的定义不完整。"""
    y = _series(seed=5)
    injected = monitoring.drift_series(y, 300, "variance", var_factor=2.5)
    origins = list(range(24, len(y) - 24, 24))
    pos = next(i for i, o in enumerate(origins) if o >= 300)
    stats = monitoring.l1_statistics(injected, origins)
    thr = monitoring.l1_threshold(stats, slice(0, pos))
    hit = monitoring.first_exceedance(stats, thr, pos)
    assert hit is not None
    assert hit - pos <= 2


def test_l1_threshold_controls_false_alarms_on_reference():
    y = _series(seed=3)
    origins = list(range(24, len(y) - 24, 24))
    stats = monitoring.l1_statistics(y, origins)
    ref = slice(0, len(origins) // 2)
    thr = monitoring.l1_threshold(stats, ref, fpr=0.05)
    assert float(np.mean(stats[ref] > thr)) <= 0.05 + 1e-9


def test_l2_needs_enough_history():
    errors = np.abs(np.random.default_rng(4).normal(size=20))
    stats = monitoring.l2_statistics(errors, slice(0, 10), k=6)
    assert np.isnan(stats[:5]).all()
    assert np.isfinite(stats[5:]).all()


def test_h1_rule():
    assert hypotheses.evaluate_h1(0.80)["status"] == "supported"
    assert hypotheses.evaluate_h1(0.87)["status"] == "not_supported"


def test_h2_requires_two_assessable_combos():
    single = hypotheses.evaluate_h2(
        [{"name": "a", "coverage_raw": 0.80, "coverage_cal": 0.89, "width_raw": 2.0, "width_cal": 2.2}]
    )
    assert single["status"] == "undetermined"

    two = hypotheses.evaluate_h2(
        [
            {"name": "a", "coverage_raw": 0.80, "coverage_cal": 0.89, "width_raw": 2.0, "width_cal": 2.2},
            {"name": "b", "coverage_raw": 0.82, "coverage_cal": 0.90, "width_raw": 1.8, "width_cal": 1.9},
        ]
    )
    assert two["status"] == "supported"

    wide = hypotheses.evaluate_h2(
        [
            {"name": "a", "coverage_raw": 0.80, "coverage_cal": 0.89, "width_raw": 2.0, "width_cal": 3.0},
            {"name": "b", "coverage_raw": 0.82, "coverage_cal": 0.90, "width_raw": 1.8, "width_cal": 2.7},
        ]
    )
    assert wide["status"] == "not_supported"


def test_h3_treats_nan_as_undetected():
    """pandas 读回缺失值得到 NaN，不能被当成 0 延迟。"""
    nan = float("nan")
    res = hypotheses.evaluate_h3(
        [
            {"name": "mean", "l1_latency_steps": [24, 24], "l2_latency_steps": [nan, nan]},
            {"name": "variance", "l1_latency_steps": [24], "l2_latency_steps": [96]},
        ],
        horizon=24,
    )
    assert res["scenarios"][0]["l2_detected"] == 0
    assert res["scenarios"][0]["success"] is False


def test_h3_requires_two_scenarios_and_ignores_undetected():
    scenarios = [
        {"name": "mean", "l1_latency_steps": [0, 0, 0], "l2_latency_steps": [24, 24, 24]},
        {"name": "variance", "l1_latency_steps": [0, 0, 0], "l2_latency_steps": [48, 48, 48]},
        {"name": "both", "l1_latency_steps": [0], "l2_latency_steps": [None]},
    ]
    res = hypotheses.evaluate_h3(scenarios, horizon=24)
    assert res["status"] == "supported"
    assert res["scenarios"][2]["success"] is False

    weak = hypotheses.evaluate_h3(
        [
            {"name": "mean", "l1_latency_steps": [24], "l2_latency_steps": [24]},
            {"name": "variance", "l1_latency_steps": [24], "l2_latency_steps": [24]},
            {"name": "both", "l1_latency_steps": [48], "l2_latency_steps": [24]},
        ],
        horizon=24,
    )
    assert weak["status"] == "not_supported"
