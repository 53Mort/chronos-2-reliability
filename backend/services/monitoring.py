"""L1 输入风险提示 与 L2 预测性能退化确认。

信号定义（刻意不同）：
- L1 只看**输入**：最近一个监测窗口（24 小时）的均值，相对参考期均值标准化后的偏离程度。
  预测发布时刻即可计算，不需要真实值。
- L2 只看**已回填的真实误差**：最近 K 个预测起点的滚动 MAE，相对参考期 MAE 的比值。
  必须等真实值到达后才能确认，因此天然滞后 H 步。

阈值公平性：
- 两个阈值都只在“无漂移参考段”上确定，目标误报率 ≤ 5% 的监测窗口（取参考段统计量的 95% 分位）。
- 实际误报率仍然报告，不以阈值构造方式代替实测。
"""

from __future__ import annotations

import numpy as np

WINDOW = 24
ROLLING_K = 6
FPR_TARGET = 0.05


def _window_means(y: np.ndarray, origins: list[int], window: int = WINDOW) -> np.ndarray:
    return np.array([float(np.mean(y[o - window + 1 : o + 1])) for o in origins])


def _window_stds(y: np.ndarray, origins: list[int], window: int = WINDOW) -> np.ndarray:
    return np.array([float(np.std(y[o - window + 1 : o + 1], ddof=1)) for o in origins])


def l1_statistics(y: np.ndarray, origins: list[int], ref_slice: slice | None = None) -> np.ndarray:
    """逐起点的输入分布偏离度 = max(均值偏离, 离散度偏离)。

    两个分量都用参考期的均值/标准差标准化。只用均值会漏掉纯方差变化，
    而方案要求 L1 覆盖“输入统计特征变化”，因此同时监测一阶与二阶矩。
    """
    means = _window_means(y, origins)
    stds = _window_stds(y, origins)
    ref = slice(None) if ref_slice is None else ref_slice

    mu_m, sd_m = float(np.mean(means[ref])), float(np.std(means[ref], ddof=1))
    mu_s, sd_s = float(np.mean(stds[ref])), float(np.std(stds[ref], ddof=1))
    sd_m = sd_m if sd_m > 1e-9 else 1.0
    sd_s = sd_s if sd_s > 1e-9 else 1.0

    z_mean = np.abs(means - mu_m) / sd_m
    z_std = np.abs(stds - mu_s) / sd_s
    return np.maximum(z_mean, z_std)


def l1_threshold(stats: np.ndarray, ref_slice: slice, fpr: float = FPR_TARGET) -> float:
    """参考段统计量的 (1-fpr) 分位；取上侧以保证参考段误报不超过目标。"""
    return float(np.quantile(stats[ref_slice], 1 - fpr, method="higher"))


def l2_statistics(errors: np.ndarray, ref_slice: slice, k: int = ROLLING_K) -> np.ndarray:
    """滚动 MAE 相对参考期 MAE 的比值；前 k-1 个点为 NaN。"""
    ref_mae = float(np.median(errors[ref_slice]))
    ref_mae = ref_mae if ref_mae > 1e-9 else 1.0
    out = np.full(len(errors), np.nan)
    for i in range(k - 1, len(errors)):
        out[i] = float(np.mean(errors[i - k + 1 : i + 1])) / ref_mae
    return out


def l2_threshold(stats: np.ndarray, ref_slice: slice, fpr: float = FPR_TARGET) -> float:
    ref = stats[ref_slice]
    ref = ref[np.isfinite(ref)]
    return float(np.quantile(ref, 1 - fpr, method="higher"))


def first_exceedance(stats: np.ndarray, threshold: float, start_idx: int) -> int | None:
    for i in range(start_idx, len(stats)):
        v = stats[i]
        if np.isfinite(v) and v > threshold:
            return i
    return None


def drift_series(
    y: np.ndarray,
    injection_idx: int,
    kind: str,
    mean_shift_sigma: float = 1.5,
    var_factor: float = 1.8,
) -> np.ndarray:
    """在 injection_idx 之后注入受控漂移。

    kind: mean / variance / both
    - mean：整体平移 mean_shift_sigma 个参考期标准差
    - variance：以参考期均值为中心，把偏离放大 var_factor 倍
    """
    out = y.copy()
    ref = y[:injection_idx]
    mu = float(np.mean(ref))
    sigma = float(np.std(ref, ddof=1)) or 1.0

    if kind in ("variance", "both"):
        out[injection_idx:] = mu + (out[injection_idx:] - mu) * var_factor
    if kind in ("mean", "both"):
        out[injection_idx:] = out[injection_idx:] + mean_shift_sigma * sigma
    return out


def evaluate_detection(
    y: np.ndarray,
    origins: list[int],
    errors: np.ndarray,
    injection_origin_pos: int,
    ref_slice: slice,
    horizon: int,
) -> dict:
    """对一条流同时跑 L1/L2，返回阈值、延迟与是否检测到。

    延迟换算成“采样步”：
    - L1 在预测发布时刻即可算，延迟 = (det - inj) * H
    - L2 必须等该起点的真实值到达，额外 +H
    """
    l1_stats = l1_statistics(y, origins, ref_slice)
    l1_thr = l1_threshold(l1_stats, ref_slice)
    l1_false_alarm = float(np.mean(l1_stats[ref_slice] > l1_thr))

    l2_stats = l2_statistics(errors, ref_slice)
    l2_thr = l2_threshold(l2_stats, ref_slice)
    l2_false_alarm = float(np.nanmean(l2_stats[ref_slice] > l2_thr)) if np.isfinite(l2_stats[ref_slice]).any() else 0.0

    l1_pos = first_exceedance(l1_stats, l1_thr, injection_origin_pos)
    l2_pos = first_exceedance(l2_stats, l2_thr, injection_origin_pos)

    return {
        "l1_threshold": round(l1_thr, 4),
        "l2_threshold": round(l2_thr, 4),
        "l1_detected": l1_pos is not None,
        "l2_detected": l2_pos is not None,
        "l1_latency_origins": None if l1_pos is None else int(l1_pos - injection_origin_pos),
        "l2_latency_origins": None if l2_pos is None else int(l2_pos - injection_origin_pos),
        "l1_latency_steps": None if l1_pos is None else int((l1_pos - injection_origin_pos) * horizon),
        "l2_latency_steps": None if l2_pos is None else int((l2_pos - injection_origin_pos) * horizon + horizon),
        "l1_false_alarm_rate": round(l1_false_alarm, 4),
        "l2_false_alarm_rate": None if l2_false_alarm is None else round(float(l2_false_alarm), 4),
        "l1_stats": l1_stats,
        "l2_stats": l2_stats,
    }
