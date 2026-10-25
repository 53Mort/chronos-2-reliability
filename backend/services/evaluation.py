"""逐 horizon 指标计算。

输入统一为形状 (n_origins, horizon) 的数组，mask 为同形状布尔数组，
只对 mask=True 的点计算指标（用于剔除插值点）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _safe_mean(x: np.ndarray) -> float:
    return float(np.mean(x)) if x.size else float("nan")


def pinball_mean(
    y: np.ndarray,
    lower: np.ndarray | None = None,
    upper: np.ndarray | None = None,
    median: np.ndarray | None = None,
) -> float:
    """0.05/0.5/0.95 分位数的平均 pinball loss（有哪档算哪档）。

    rho_q(y - y_hat) = max(q * (y - y_hat), (q - 1) * (y - y_hat))
    """
    levels = []
    if lower is not None:
        levels.append((0.05, lower))
    if median is not None:
        levels.append((0.5, median))
    if upper is not None:
        levels.append((0.95, upper))
    if not levels:
        return float("nan")
    losses = []
    for q, pred in levels:
        diff = y - pred
        losses.append(np.maximum(q * diff, (q - 1) * diff))
    return float(np.mean(np.stack(losses)))


def score_arrays(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mask: np.ndarray,
    lower: np.ndarray | None = None,
    upper: np.ndarray | None = None,
    median: np.ndarray | None = None,
) -> dict:
    """整体指标（所有 horizon 合并）。"""
    err = (y_pred - y_true)[mask]
    out = {
        "mae": round(_safe_mean(np.abs(err)), 4),
        "rmse": round(float(np.sqrt(_safe_mean(err**2))), 4),
        "n_points": int(mask.sum()),
    }
    if lower is not None and upper is not None:
        yt, lo, hi = y_true[mask], lower[mask], upper[mask]
        covered = (yt >= lo) & (yt <= hi)
        out.update(
            {
                "coverage": round(_safe_mean(covered.astype(float)), 4),
                "width_mean": round(_safe_mean(hi - lo), 4),
                "pinball_mean": round(
                    pinball_mean(
                        yt,
                        lo,
                        hi,
                        None if median is None else median[mask],
                    ),
                    4,
                ),
            }
        )
    return out


def per_horizon_frame(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mask: np.ndarray,
    lower: np.ndarray | None = None,
    upper: np.ndarray | None = None,
    median: np.ndarray | None = None,
) -> pd.DataFrame:
    rows = []
    for h in range(y_true.shape[1]):
        m = mask[:, h]
        if not m.any():
            continue
        err = y_pred[m, h] - y_true[m, h]
        row = {
            "horizon": h + 1,
            "mae": round(float(np.abs(err).mean()), 4),
            "rmse": round(float(np.sqrt((err**2).mean())), 4),
            "n_points": int(m.sum()),
        }
        if lower is not None and upper is not None:
            yt, lo, hi = y_true[m, h], lower[m, h], upper[m, h]
            row["coverage"] = round(float(((yt >= lo) & (yt <= hi)).mean()), 4)
            row["width_mean"] = round(float((hi - lo).mean()), 4)
            row["pinball_mean"] = round(
                pinball_mean(yt, lo, hi, None if median is None else median[m, h]),
                4,
            )
        rows.append(row)
    return pd.DataFrame(rows)


def coverage_gap(coverage: float, nominal: float = 0.90) -> float:
    return round(abs(coverage - nominal), 4)
