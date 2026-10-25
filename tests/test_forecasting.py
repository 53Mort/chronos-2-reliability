"""校验基线在长 horizon 下的形状与因果性。"""

import numpy as np

from backend.services import forecasting


def test_seasonal_naive_short_horizon():
    y = np.arange(100, dtype=float)
    out = forecasting.seasonal_naive_predict(y, [99], 24)
    assert out.shape == (1, 24)
    assert out[0].tolist() == y[76:100].tolist()


def test_seasonal_naive_repeats_last_season_for_long_horizon():
    """H=48 时，第 25–48 步只能重复已观测到的最后一个 24 小时窗口。"""
    y = np.arange(100, dtype=float)
    out = forecasting.seasonal_naive_predict(y, [99], 48)
    assert out.shape == (1, 48)
    assert out[0, :24].tolist() == y[76:100].tolist()
    assert out[0, 24:].tolist() == y[76:100].tolist()


def test_seasonal_naive_never_uses_future_values():
    y = np.arange(100, dtype=float)
    out = forecasting.seasonal_naive_predict(y, [99], 48)
    assert out.max() <= y[99]
