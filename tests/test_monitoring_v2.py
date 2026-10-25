import numpy as np
import pytest

from backend.services import monitoring, monitoring_v2


def test_hourly_positions_keep_full_window():
    pos = monitoring_v2.hourly_positions(100, 200, 24)
    assert pos[0] == 123
    assert pos[-1] == 199
    assert len(pos) == 77


def test_short_window_reacts_stronger_to_step():
    """同一时点（注入后 3 小时）短窗统计量应明显更大：这是“24 小时窗口稀释阶跃”的直接检验。"""
    z = {"window24": [], "window6": []}
    for seed in range(50):
        rng = np.random.default_rng(seed)
        seg = rng.normal(0.0, 1.0, 400)
        seg[250:] += 1.5
        pos = np.arange(23, 400)
        ref = pos < 200
        at = int(np.searchsorted(pos, 253))
        for variant in z:
            stats = monitoring_v2.l1_statistic(seg, pos, ref, variant)
            z[variant].append(float(stats[at]))

    assert np.median(z["window6"]) > np.median(z["window24"])


def test_detect_ignores_exceedance_before_injection():
    stats = np.array([5.0, 5.0, 0.0, 0.0, 3.0])
    pos = np.arange(0, 5)
    idx = monitoring_v2.detect(stats, thr=2.0, positions=pos, inject_index=3)
    assert idx == 4


def test_l2_latency_uses_availability_time():
    origins = list(range(0, 480, 24))
    errors = np.full(len(origins), 0.1)
    errors[13] = 5.0

    out = monitoring_v2.l2_run(errors, origins, inject_index=300, horizon=24, ref_origins_end=8)
    assert out["detected"] is True
    # 检出起点 origins[13]=312，真实值到齐时刻 312+24=336，注入在 300 → 延迟 36 小时
    assert out["latency_hours"] == 36


def test_threshold_controls_false_alarms_on_reference():
    rng = np.random.default_rng(1)
    seg = rng.normal(0.0, 1.0, 600)
    pos = np.arange(23, 600)
    ref = pos < 300
    stats = monitoring_v2.l1_statistic(seg, pos, ref, "window24")
    thr = monitoring_v2.threshold(stats, ref)
    assert float(np.mean(stats[ref] > thr)) <= 0.05


def test_unknown_variant_rejected():
    seg = np.zeros(100)
    pos = np.arange(23, 100)
    ref = pos < 60
    with pytest.raises(ValueError):
        monitoring_v2.l1_statistic(seg, pos, ref, "nope")


def test_l2_run_reuses_monitoring_threshold():
    origins = list(range(0, 480, 24))
    errors = np.linspace(1.0, 2.0, len(origins))
    out = monitoring_v2.l2_run(errors, origins, inject_index=400, horizon=24, ref_origins_end=8)
    expected = monitoring.l2_threshold(monitoring.l2_statistics(errors, slice(0, 8)), slice(0, 8))
    assert out["threshold"] == pytest.approx(expected, abs=1e-4)
