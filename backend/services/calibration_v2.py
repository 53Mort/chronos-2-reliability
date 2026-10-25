"""相位感知的静态校准（post-hoc 改进，不替换 W6 冻结结论）。

动机（见 experiments/results/failure_analysis.md 的 F1）：
校准段与测试段的预测起点时刻不同（Household 11:00 vs 15:00，相差 4 小时），
而 W6 的 q 是按“horizon 序号”拟合再按“同一序号”套用的。同一序号在两个段里
对应不同钟点，于是校准段夜间学到的扩张量被贴到了测试段的白天，夜间低谷
（01:00–05:00）的覆盖率无法被修正。

做法：
1. 校准起点取 stride=1（逐小时），让每个（horizon, 目标钟点）都有足够样本；
2. 分数按（h, 目标钟点）分桶，沿用同一有限样本规则 k = ceil((n_cal+1)(1-alpha))；
3. 某桶样本不足（k > n）时退回该 horizon 的边际 q，并标记 used_fallback；
4. 预测时按“目标时刻的小时”查表扩张。

统计说明：逐小时起点高度重叠，桶内样本并不独立，因此这里的 q 只作经验分位数
解释，不主张有限样本覆盖保证；样本量同时报告原始计数与桶数。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import calibration

HOURS_PER_DAY = 24


def target_hours(ts: pd.Series, origins: list[int], horizon: int) -> np.ndarray:
    """返回 (n_origins, horizon) 的目标时刻小时（0-23）。"""
    hours = ts.dt.hour.to_numpy().astype(int)
    idx = np.asarray(origins, dtype=int)[:, None] + np.arange(1, horizon + 1)[None, :]
    return hours[idx]


def fit_phase_thresholds(
    scores: np.ndarray,
    hours: np.ndarray,
    alpha: float = 0.10,
    min_samples: int = 100,
) -> dict:
    """按（horizon, 目标钟点）分桶求 q。

    scores: (n_cal, horizon)，允许 NaN。
    hours:  (n_cal, horizon)，取值 0-23。
    返回 q / k / n_cal 均为 (horizon, 24)；样本不足的桶用该 horizon 的边际 q 兜底。
    """
    scores = np.asarray(scores, dtype=float)
    hours = np.asarray(hours, dtype=int)
    if scores.shape != hours.shape:
        raise ValueError(f"scores 与 hours 形状不一致：{scores.shape} vs {hours.shape}")

    n_h = scores.shape[1]
    q = np.full((n_h, HOURS_PER_DAY), np.nan)
    k = np.zeros((n_h, HOURS_PER_DAY), dtype=int)
    n_cal = np.zeros((n_h, HOURS_PER_DAY), dtype=int)
    used_fallback = np.zeros((n_h, HOURS_PER_DAY), dtype=bool)

    marginal = calibration.fit_thresholds(scores, alpha=alpha, min_samples=min_samples)["q"]

    for h in range(n_h):
        col = scores[:, h]
        for hour in range(HOURS_PER_DAY):
            vals = col[(hours[:, h] == hour) & np.isfinite(col)]
            n_cal[h, hour] = len(vals)
            order = calibration.quantile_order(len(vals), alpha)
            if order is None:
                used_fallback[h, hour] = True
                q[h, hour] = marginal[h] if np.isfinite(marginal[h]) else 0.0
                continue
            k[h, hour] = order
            q[h, hour] = float(np.sort(vals)[order - 1])

    q = np.where(np.isfinite(q), q, 0.0)
    return {
        "q": q,
        "k": k,
        "n_cal": n_cal,
        "used_fallback": used_fallback,
        "enough_for_stable": n_cal >= min_samples,
        "q_marginal": marginal,
        "alpha": alpha,
    }


def expand_phase(
    lower: np.ndarray, upper: np.ndarray, hours: np.ndarray, q: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """按每个点的目标小时取对应 q 并扩张区间。"""
    hours = np.asarray(hours, dtype=int)
    extra = np.empty(hours.shape, dtype=float)
    for h in range(hours.shape[1]):
        extra[:, h] = q[h][hours[:, h]]
    return lower - extra, upper + extra


def phase_table(fitted: dict, horizon: int) -> pd.DataFrame:
    """把 (horizon, 24) 的拟合结果摊平成可写 CSV 的表。"""
    rows = []
    for h in range(horizon):
        for hour in range(HOURS_PER_DAY):
            rows.append(
                {
                    "horizon": h + 1,
                    "target_hour": hour,
                    "n_cal": int(fitted["n_cal"][h, hour]),
                    "k": int(fitted["k"][h, hour]),
                    "q": round(float(fitted["q"][h, hour]), 4),
                    "used_fallback": bool(fitted["used_fallback"][h, hour]),
                    "enough_for_stable": bool(fitted["enough_for_stable"][h, hour]),
                }
            )
    return pd.DataFrame(rows)
