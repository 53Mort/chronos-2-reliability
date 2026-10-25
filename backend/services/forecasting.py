"""模型封装：Chronos-2 主模型 + 两个点预测基线。

所有函数返回形状为 (n_origins, horizon) 的数组，行顺序与传入的 origins 一致。
模型配置取自 W1/W2 的冻结结论，不在此处另行调参。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

FROZEN = {
    "model_id": "amazon/chronos-2",
    "context_length": 2048,
    "batch_size": 32,
    "quantile_levels": [0.05, 0.5, 0.95],
    "device": "cuda",
}

SEASON = 24
TRAIN_WINDOW = 8760
REFIT_EVERY = 24

_PIPELINE_CACHE: dict[str, object] = {}


def _get_pipeline(model_id: str):
    """进程内缓存，避免每次请求都重新加载权重。"""
    if model_id not in _PIPELINE_CACHE:
        from chronos import BaseChronosPipeline

        _PIPELINE_CACHE[model_id] = BaseChronosPipeline.from_pretrained(
            model_id, device_map=FROZEN["device"]
        )
    return _PIPELINE_CACHE[model_id]


def chronos_predict(
    y: np.ndarray,
    ts: pd.Series,
    origins: list[int],
    horizon: int,
    context: int = FROZEN["context_length"],
    model_id: str = FROZEN["model_id"],
) -> dict:
    """批量推理：把所有起点拼成多序列一次送入模型。"""
    frames = [
        pd.DataFrame(
            {
                "id": f"o{i:04d}",
                "timestamp": ts.iloc[o - context + 1 : o + 1].to_numpy(),
                "target": y[o - context + 1 : o + 1],
            }
        )
        for i, o in enumerate(origins)
    ]
    ctx_df = pd.concat(frames, ignore_index=True)

    pipeline = _get_pipeline(model_id)
    pred = pipeline.predict_df(
        ctx_df,
        prediction_length=horizon,
        quantile_levels=FROZEN["quantile_levels"],
        id_column="id",
        timestamp_column="timestamp",
        target="target",
        batch_size=FROZEN["batch_size"],
        context_length=context,
        cross_learning=False,
    ).reset_index(drop=True)

    n = len(origins)
    out = {k: np.empty((n, horizon)) for k in ("point", "q05", "q50", "q95")}
    for i in range(n):
        sub = pred[pred["id"] == f"o{i:04d}"].sort_values("timestamp")
        if len(sub) != horizon:
            raise RuntimeError(f"起点 {i} 预测步数异常：{len(sub)} != {horizon}")
        out["point"][i] = sub["predictions"].to_numpy()
        out["q05"][i] = sub["0.05"].to_numpy()
        out["q50"][i] = sub["0.5"].to_numpy()
        out["q95"][i] = sub["0.95"].to_numpy()
    return out


def seasonal_naive_predict(y: np.ndarray, origins: list[int], horizon: int, season: int = SEASON) -> np.ndarray:
    """季节性朴素：重复上一个季节窗口。

    H > season 时只能重复已观测到的最后一个周期（更远的真实值在当时不可知），
    因此把最后一个季节窗口平铺到 H 步。
    """
    base = np.stack([y[o - season + 1 : o + 1] for o in origins])
    reps = int(np.ceil(horizon / season))
    return np.tile(base, (1, reps))[:, :horizon]


def _lag_matrix(y: np.ndarray) -> np.ndarray:
    n = len(y)
    lags = list(range(1, SEASON + 1)) + [168]
    out = np.full((n, len(lags)), np.nan)
    for j, lag in enumerate(lags):
        out[lag:, j] = y[:-lag]
    return out


def hgb_predict(
    y: np.ndarray,
    ts: pd.Series,
    origins: list[int],
    horizon: int,
    refit_every: int = REFIT_EVERY,
    is_imputed: np.ndarray | None = None,
) -> np.ndarray:
    """direct multi-step：每个 horizon 一个模型，按起点块重训。

    is_imputed 给定时，训练样本只保留“滞后特征与目标全部为真实观测”的行，
    避免用插值出来的值训练基线。
    """
    lag_matrix = _lag_matrix(y)
    hour = ts.dt.hour.to_numpy()
    dow = ts.dt.day_of_week.to_numpy()
    weekend = (dow >= 5).astype(float)
    out = np.empty((len(origins), horizon))
    bad = None
    if is_imputed is not None:
        bad = np.concatenate([[0], np.cumsum(is_imputed.astype(np.int64))])

    for block_start in range(0, len(origins), refit_every):
        block = origins[block_start : block_start + refit_every]
        cutoff = block[0]
        models = []
        for h in range(1, horizon + 1):
            idx = np.arange(max(168, cutoff - TRAIN_WINDOW), cutoff - h + 1)
            lags = lag_matrix[idx]
            y_t = y[idx + h]
            keep = np.isfinite(lags).all(axis=1) & np.isfinite(y_t)
            if bad is not None:
                keep &= (bad[idx + h + 1] - bad[idx - 168]) == 0
            idx, lags, y_t = idx[keep], lags[keep], y_t[keep]
            tgt = idx + h
            X = np.column_stack([lags, hour[tgt], dow[tgt], weekend[tgt]])
            model = HistGradientBoostingRegressor(
                max_iter=150, learning_rate=0.1, max_leaf_nodes=31, early_stopping=False, random_state=0
            )
            model.fit(X, y_t)
            models.append(model)

        for j, o in enumerate(block):
            for h in range(1, horizon + 1):
                x = np.concatenate(
                    [lag_matrix[o], [hour[o + h], dow[o + h], weekend[o + h]]]
                ).reshape(1, -1)
                out[block_start + j, h - 1] = models[h - 1].predict(x)[0]
    return out
