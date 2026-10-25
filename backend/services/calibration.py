"""静态非负分数 conformal 风格区间校准（逐 horizon 独立）。

定义（alpha=0.10，名义 90% 区间）：
    s = max(L - y, y - U, 0)
    k = ceil((n_cal + 1) * (1 - alpha))
    q = 第 k 小的 s（k <= n_cal 时存在）
    [L - q, U + q]

约束：
- 只扩张、不收缩，因此只用于修复覆盖不足，不用于纠正过覆盖。
- 不同 horizon 的分数不池化。
- k > n_cal 时返回“校准样本不足”，不伪造阈值。
"""

from __future__ import annotations

import math

import numpy as np


def conformal_scores(lower: np.ndarray, upper: np.ndarray, y_true: np.ndarray) -> np.ndarray:
    """返回逐点非负校准分数，形状与输入一致。"""
    return np.maximum(np.maximum(lower - y_true, y_true - upper), 0.0)


def quantile_order(n: int, alpha: float) -> int | None:
    """有限样本修正阶数 k；超出可用样本数时返回 None。"""
    k = math.ceil((n + 1) * (1 - alpha))
    return k if 0 < k <= n else None


def fit_thresholds(
    scores: np.ndarray, alpha: float = 0.10, min_samples: int = 100
) -> dict:
    """按列（horizon）分别求 q。

    scores: (n_cal, horizon)，允许含 NaN（未评分的点）。
    返回 q / k / n_cal / sufficient / enough_for_stable。
    """
    n_h = scores.shape[1]
    q = np.full(n_h, np.nan)
    k_arr = np.zeros(n_h, dtype=int)
    n_arr = np.zeros(n_h, dtype=int)
    sufficient = np.zeros(n_h, dtype=bool)

    for h in range(n_h):
        col = scores[:, h]
        col = col[np.isfinite(col)]
        n = len(col)
        n_arr[h] = n
        k = quantile_order(n, alpha)
        if k is None:
            continue
        k_arr[h] = k
        q[h] = np.sort(col)[k - 1]
        sufficient[h] = True

    return {
        "q": q,
        "k": k_arr,
        "n_cal": n_arr,
        "sufficient": sufficient,
        "enough_for_stable": n_arr >= min_samples,
        "alpha": alpha,
    }


def expand(lower: np.ndarray, upper: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """用逐 horizon 的 q 扩张区间；q 为 NaN 的 horizon 原样返回。"""
    q_row = np.where(np.isfinite(q), q, 0.0)[None, :]
    return lower - q_row, upper + q_row
