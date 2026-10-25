"""以“预测起点”为块的 moving-block bootstrap。

为什么按起点分块：
- 同一预测起点内的 H 个预测点天然相关（多步重叠、同一上下文）。
- 起点之间按 stride=H 不重叠，因此“一个起点 = 一个长度 H 的时间块”，
  重采样起点即等价于块长为 H 的块 bootstrap，且自动保留配对结构。

注意：块长以“起点个数”计。主配置 H=24 时，1 个起点 = 24 小时 = 主预测步长 H；
2 个起点对应 2H。H/2 在不重叠起点设计下不可表示，敏感性分析使用 1/2/4 个起点代替。
"""

from __future__ import annotations

from typing import Callable

import numpy as np


def block_indices(n_origins: int, block_len: int, rng: np.random.Generator) -> np.ndarray:
    """有放回抽取若干连续块（环形），返回被选中的起点下标。"""
    n_blocks = int(np.ceil(n_origins / block_len))
    starts = rng.integers(0, n_origins, size=n_blocks)
    return np.concatenate([(np.arange(s, s + block_len) % n_origins) for s in starts])


def bootstrap_ci(
    stat_fn: Callable[[np.ndarray], float],
    n_origins: int,
    n_resamples: int = 1000,
    block_len: int = 1,
    seed: int = 0,
    ci: float = 0.95,
) -> dict:
    """对任意统计量做块 bootstrap，返回点估计与百分位区间。"""
    rng = np.random.default_rng(seed)
    samples = np.array(
        [stat_fn(block_indices(n_origins, block_len, rng)) for _ in range(n_resamples)]
    )
    alpha = (1 - ci) / 2
    return {
        "point": float(stat_fn(np.arange(n_origins))),
        "lo": float(np.percentile(samples, 100 * alpha)),
        "hi": float(np.percentile(samples, 100 * (1 - alpha))),
        "samples": samples,
        "n_resamples": n_resamples,
        "block_len_origins": block_len,
        "block_len_hours": None,
    }


def paired_bootstrap_ci(
    stat_a: Callable[[np.ndarray], float],
    stat_b: Callable[[np.ndarray], float],
    n_origins: int,
    n_resamples: int = 1000,
    block_len: int = 1,
    seed: int = 0,
    ci: float = 0.95,
) -> dict:
    """配对块 bootstrap：每次对同一组起点同时计算两个模型，估计差值区间。"""

    def diff(idx: np.ndarray) -> float:
        return stat_a(idx) - stat_b(idx)

    rng = np.random.default_rng(seed)
    samples = np.array(
        [diff(block_indices(n_origins, block_len, rng)) for _ in range(n_resamples)]
    )
    alpha = (1 - ci) / 2
    return {
        "point": float(diff(np.arange(n_origins))),
        "lo": float(np.percentile(samples, 100 * alpha)),
        "hi": float(np.percentile(samples, 100 * (1 - alpha))),
        "samples": samples,
        "n_resamples": n_resamples,
        "block_len_origins": block_len,
    }
