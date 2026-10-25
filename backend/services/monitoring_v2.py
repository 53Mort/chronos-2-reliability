"""小时级 L1 监测（post-hoc 监测 v2）。

背景（见 failure_analysis.md 的 F3）：
- W6 的 L1 只在 stride=H=24 的起点上计算，延迟分辨率是 24 小时，“提前 12 步”实际等价于
  “早一个起点”；
- 24 小时窗口会把突变稀释成 1/24；
- Chronos-2 在 2–3 个观测内跟随水平漂移，使 L2 的“必然滞后 H 步”前提失效。

本模块把 L1 改成逐小时评估，并提供四种记忆长度的统计量：
    window24  24 小时滚动窗口的 max(水平偏离, 离散度偏离)（W6 原统计量，仅改为逐小时）
    window6   6 小时滚动窗口，同上（主变体，运行前固定）
    ewma6     halflife=6h 的指数加权水平与方差偏离
    cusum     标准化残差上的双侧 CUSUM（k=0.5），只针对水平漂移

所有阈值都取自同一段无漂移参考期，目标误报率 ≤5%；统计量、阈值、延迟口径
在运行前固定，不在看到结果后调整。
"""

from __future__ import annotations

import numpy as np

from . import monitoring

PRIMARY_VARIANT = "window6"
VARIANTS = ("window24", "window6", "ewma6", "cusum")
EWMA_HALFLIFE = 6.0
CUSUM_K = 0.5


def hourly_positions(start: int, end: int, window: int = 24) -> np.ndarray:
    """逐小时起点；保留足够窗口，保证每个位置都能算完整统计量。"""
    return np.arange(start + window - 1, end, dtype=int)


def _rolling_mean_std(seg: np.ndarray, pos: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray]:
    c1 = np.concatenate([[0.0], np.cumsum(seg)])
    c2 = np.concatenate([[0.0], np.cumsum(seg * seg)])
    s1 = c1[pos + 1] - c1[pos - window + 1]
    s2 = c2[pos + 1] - c2[pos - window + 1]
    mean = s1 / window
    var = np.maximum((s2 - window * mean * mean) / (window - 1), 0.0)
    return mean, np.sqrt(var)


def _ewma(values: np.ndarray, alpha: float) -> np.ndarray:
    out = np.empty(len(values), dtype=float)
    acc = float(values[0])
    for i, v in enumerate(values):
        acc = (1 - alpha) * acc + alpha * float(v)
        out[i] = acc
    return out


def _cusum(values: np.ndarray, k: float) -> np.ndarray:
    sp = sn = 0.0
    out = np.empty(len(values), dtype=float)
    for i, z in enumerate(values):
        sp = max(0.0, sp + float(z) - k)
        sn = max(0.0, sn - float(z) - k)
        out[i] = max(sp, sn)
    return out


def l1_statistic(
    seg: np.ndarray,
    pos: np.ndarray,
    ref_mask: np.ndarray,
    variant: str,
) -> np.ndarray:
    """在逐小时位置上计算 L1 统计量（越大越异常）。

    seg: 测试段序列（从段起点开始）。
    pos: 段内位置（相对 seg）。
    ref_mask: 与 pos 等长的布尔数组，标记无漂移参考期。
    """
    if variant not in VARIANTS:
        raise ValueError(f"未知变体 {variant}，可选 {VARIANTS}")
    if ref_mask.sum() < 10:
        raise ValueError("参考期样本太少，无法定阈值")

    if variant in ("window24", "window6"):
        window = 24 if variant == "window24" else 6
        mean, std = _rolling_mean_std(seg, pos, window)
        return _combine_z(mean, std, ref_mask)

    if variant == "ewma6":
        alpha = 1.0 - 2 ** (-1.0 / EWMA_HALFLIFE)
        mu0 = float(np.mean(seg[pos[ref_mask]]))
        level = _ewma(seg, alpha)[pos]
        var = _ewma((seg - mu0) ** 2, alpha)[pos]
        return _combine_z(level, var, ref_mask)

    mu0 = float(np.mean(seg[pos[ref_mask]]))
    sd0 = float(np.std(seg[pos[ref_mask]], ddof=1)) or 1.0
    cus = _cusum((seg - mu0) / sd0, CUSUM_K)
    stats = cus[pos]
    center = float(np.median(stats[ref_mask]))
    scale = float(np.std(stats[ref_mask], ddof=1)) or 1.0
    return np.abs(stats - center) / scale


def _combine_z(level: np.ndarray, spread: np.ndarray, ref_mask: np.ndarray) -> np.ndarray:
    """两个分量各自用参考期均值/标准差标准化，取较大者。"""
    mu_l, sd_l = float(np.mean(level[ref_mask])), float(np.std(level[ref_mask], ddof=1))
    mu_s, sd_s = float(np.mean(spread[ref_mask])), float(np.std(spread[ref_mask], ddof=1))
    sd_l = sd_l if sd_l > 1e-9 else 1.0
    sd_s = sd_s if sd_s > 1e-9 else 1.0
    return np.maximum(np.abs(level - mu_l) / sd_l, np.abs(spread - mu_s) / sd_s)


def threshold(stats: np.ndarray, ref_mask: np.ndarray, fpr: float = 0.05) -> float:
    return float(np.quantile(stats[ref_mask], 1 - fpr, method="higher"))


def detect(stats: np.ndarray, thr: float, positions: np.ndarray, inject_index: int) -> int | None:
    """返回第一个超过阈值的位置索引（要求时刻 ≥ 注入时刻）。"""
    start = int(np.searchsorted(positions, inject_index))
    for i in range(start, len(stats)):
        if np.isfinite(stats[i]) and stats[i] > thr:
            return i
    return None


def l1_run(
    y: np.ndarray,
    test_start: int,
    test_end: int,
    inject_index: int,
    ref_end: int,
    window: int = 24,
) -> dict:
    """对一条漂移流跑全部 L1 变体，返回每种的延迟（小时）与误报率。"""
    seg = y[test_start:test_end]
    pos_abs = hourly_positions(test_start, test_end, window)
    pos = pos_abs - test_start
    ref_mask = pos_abs < ref_end

    out = {}
    for variant in VARIANTS:
        stats = l1_statistic(seg, pos, ref_mask, variant)
        thr = threshold(stats, ref_mask)
        idx = detect(stats, thr, pos_abs, inject_index)
        out[variant] = {
            "detected": idx is not None,
            "latency_hours": None if idx is None else int(pos_abs[idx] - inject_index),
            "false_alarm_rate": round(float(np.mean(stats[ref_mask] > thr)), 4),
            "threshold": round(thr, 4),
        }
    return out


def l2_run(
    errors: np.ndarray,
    origins: list[int],
    inject_index: int,
    horizon: int,
    ref_origins_end: int,
) -> dict:
    """L2 的延迟按“该起点的真实值全部到齐”计：t = origins[i] + H。

    只从“可用时刻 ≥ 注入时刻”的起点开始找，避免把注入前发布、注入后才到齐的
    误差算成一次检出。
    """
    ref_slice = slice(0, ref_origins_end)
    stats = monitoring.l2_statistics(errors, ref_slice)
    thr = monitoring.l2_threshold(stats, ref_slice)
    ref = stats[ref_slice]
    fpr = float(np.nanmean(ref > thr)) if np.isfinite(ref).any() else 0.0

    start = next((i for i, o in enumerate(origins) if o + horizon >= inject_index), None)
    pos = None if start is None else monitoring.first_exceedance(stats, thr, start)
    return {
        "detected": pos is not None,
        "latency_hours": None if pos is None else int(origins[pos] + horizon - inject_index),
        "false_alarm_rate": round(float(fpr), 4),
        "threshold": round(thr, 4),
    }
