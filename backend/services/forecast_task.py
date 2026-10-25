"""预测任务执行与结果组装（W4）。

一次任务 = 一个数据集 + 一个预测起点 + 一个固定 horizon。
真实值只有在数据里确实存在时才回填，否则 points.status 保持 pending。
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from .. import db
from . import evaluation, forecasting

CONTEXT_FOR_CHART = 168


def _resolve_origin(ts: pd.Series, origin_ts: str | None, default_origin_ts: str | None, horizon: int) -> int:
    n = len(ts)
    candidate = origin_ts or default_origin_ts
    if candidate:
        hits = np.flatnonzero(ts.to_numpy() == np.datetime64(pd.Timestamp(candidate)))
        if len(hits) == 0:
            raise ValueError(f"预测起点 {candidate} 不在数据集时间戳中")
        idx = int(hits[0])
    else:
        idx = n - horizon - 1
    if idx - forecasting.FROZEN["context_length"] + 1 < 0:
        raise ValueError("预测起点之前的上下文不足，请选择更靠后的起点")
    if idx + horizon >= n:
        raise ValueError("预测起点之后的真实值不足，请选择更靠前的起点")
    return idx


def run_forecast(dataset_id: int, horizon: int = 24, origin_ts: str | None = None) -> int:
    ds = db.get_dataset(dataset_id)
    if ds is None:
        raise ValueError(f"数据集 {dataset_id} 不存在")

    df = pd.read_parquet(Path(ds["path"])).sort_values("timestamp").reset_index(drop=True)
    y = df["y"].to_numpy(dtype="float64")
    ts = df["timestamp"]
    origin_idx = _resolve_origin(ts, origin_ts, ds["default_origin_ts"], horizon)

    forecast_id = db.insert_forecast(
        dataset_id, forecasting.FROZEN["model_id"], horizon, str(ts.iloc[origin_idx])
    )
    try:
        started = time.perf_counter()
        pred = forecasting.chronos_predict(y, ts, [origin_idx], horizon)
        elapsed = round(time.perf_counter() - started, 2)
        actual = y[origin_idx + 1 : origin_idx + 1 + horizon]
        mask = np.isfinite(actual)[None, :]
        metrics = evaluation.score_arrays(
            actual[None, :], pred["point"], mask, pred["q05"], pred["q95"], pred["q50"]
        )
        metrics["elapsed_s"] = elapsed

        points = []
        for h in range(horizon):
            points.append(
                {
                    "horizon_h": h + 1,
                    "target_ts": str(ts.iloc[origin_idx + 1 + h]),
                    "y_pred": float(pred["point"][0, h]),
                    "q05": float(pred["q05"][0, h]),
                    "q50": float(pred["q50"][0, h]),
                    "q95": float(pred["q95"][0, h]),
                    "actual_value": float(actual[h]) if np.isfinite(actual[h]) else None,
                    "status": "scored" if np.isfinite(actual[h]) else "pending",
                }
            )
        db.insert_points(forecast_id, points)
        db.finish_forecast(forecast_id, "completed", metrics, None)
        return forecast_id
    except Exception as exc:  # noqa: BLE001
        db.finish_forecast(forecast_id, "failed", None, f"{type(exc).__name__}: {exc}")
        raise


def build_payload(forecast_id: int) -> dict:
    fc = db.get_forecast(forecast_id)
    if fc is None:
        raise ValueError(f"任务 {forecast_id} 不存在")

    df = pd.read_parquet(Path(fc["dataset_path"])).sort_values("timestamp").reset_index(drop=True)
    ts = df["timestamp"]
    y = df["y"].to_numpy(dtype="float64")
    origin_idx = int(np.flatnonzero(ts.to_numpy() == np.datetime64(pd.Timestamp(fc["origin_ts"])))[0])
    start = max(0, origin_idx - CONTEXT_FOR_CHART + 1)
    context = [
        {"timestamp": str(ts.iloc[i]), "y": float(y[i])}
        for i in range(start, origin_idx + 1)
        if np.isfinite(y[i])
    ]

    return {
        "id": fc["id"],
        "dataset_id": fc["dataset_id"],
        "dataset_name": fc["dataset_name"],
        "model": fc["model"],
        "horizon": fc["horizon"],
        "origin_ts": fc["origin_ts"],
        "status": fc["status"],
        "created_at": fc["created_at"],
        "finished_at": fc["finished_at"],
        "metrics": fc["metrics"],
        "error": fc["error"],
        "context": context,
        "points": fc["points"],
    }
