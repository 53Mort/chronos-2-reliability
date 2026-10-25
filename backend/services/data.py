"""数据切分、预测起点构造与防泄漏校验。

约定：
- 所有时间切分来自 experiments/configs/splits.json，不在代码里硬编码日期。
- 预测起点 o 表示“上下文最后一个观测的下标”，未来真值从 o+1 开始。
- 测试段在 W6 之前禁止使用，本模块提供显式开关，默认拒绝。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CLEAN_DATA = ROOT / "data" / "interim" / "household_clean.parquet"
SPLITS_FILE = ROOT / "experiments" / "configs" / "splits.json"

DATASETS = {
    "household": {
        "clean": CLEAN_DATA,
        "splits": SPLITS_FILE,
        "target": "Global_active_power",
        "label": "Household 小时级",
    },
    "metro": {
        "clean": ROOT / "data" / "interim" / "metro_clean.parquet",
        "splits": ROOT / "experiments" / "configs" / "splits_metro.json",
        "target": "traffic_volume",
        "label": "Metro 交通流量",
    },
}

SEGMENTS = ("train", "val", "cal", "test")


@dataclass(frozen=True)
class Dataset:
    y: np.ndarray
    is_imputed: np.ndarray
    ts: pd.Series
    splits: dict

    def bounds(self, segment: str) -> tuple[int, int]:
        info = self.splits["segments"][segment]
        return info["row_start"], info["row_end_exclusive"]

    def assert_usable(self, segment: str, allow_test: bool = False) -> None:
        if segment == "test" and not allow_test:
            raise PermissionError(
                "测试段在 W6 之前禁止使用；如确需评估，必须显式传入 allow_test=True 并记录在实验日志中"
            )


def load(dataset: str = "household", clean_data: Path | None = None, splits_file: Path | None = None) -> Dataset:
    if dataset not in DATASETS:
        raise KeyError(f"未知数据集 {dataset}，可选：{list(DATASETS)}")
    cfg = DATASETS[dataset]
    clean_data = Path(clean_data or cfg["clean"])
    splits_file = Path(splits_file or cfg["splits"])
    df = pd.read_parquet(clean_data).sort_values("timestamp").reset_index(drop=True)
    splits = json.loads(splits_file.read_text(encoding="utf-8"))
    return Dataset(
        y=df["y"].to_numpy(dtype="float64"),
        is_imputed=df["is_imputed"].to_numpy(dtype=bool),
        ts=df["timestamp"],
        splits=splits,
    )


def make_origins(
    data: Dataset,
    segment: str,
    horizon: int,
    stride: int | None = None,
    context: int = 1,
    max_origins: int | None = None,
    allow_test: bool = False,
) -> list[int]:
    """在指定段内按 stride（默认 H）取不重叠预测起点。

    条件：上下文完整可算、未来 H 步全部为真实观测（非缺失且非插值）。
    """
    data.assert_usable(segment, allow_test=allow_test)
    start, end = data.bounds(segment)
    stride = horizon if stride is None else stride
    y, imputed = data.y, data.is_imputed

    origins: list[int] = []
    o = start
    while o + horizon < end and (max_origins is None or len(origins) < max_origins):
        if o - context + 1 >= 0:
            ctx = y[o - context + 1 : o + 1]
            fut = y[o + 1 : o + 1 + horizon]
            fut_ok = not imputed[o + 1 : o + 1 + horizon].any()
            if np.isfinite(ctx).all() and np.isfinite(fut).all() and fut_ok:
                origins.append(int(o))
        o += stride
    return origins


def assert_no_leakage(data: Dataset, horizon: int) -> dict:
    """校验校准段预测起点与测试段之间满足 purge 要求。"""
    cal_start, _ = data.bounds("cal")
    _, cal_end = data.bounds("cal")
    test_start, _ = data.bounds("test")
    test_ts = pd.Timestamp(data.ts.iloc[test_start])
    cal_end_ts = pd.Timestamp(data.ts.iloc[cal_end - 1])
    max_cal_origin_ts = cal_end_ts - pd.Timedelta(hours=horizon)

    last_cal_origin = max_cal_origin_ts
    last_cal_target = last_cal_origin + pd.Timedelta(hours=horizon)
    ok = last_cal_target < test_ts

    report = {
        "horizon": horizon,
        "cal_start_ts": str(pd.Timestamp(data.ts.iloc[cal_start])),
        "cal_end_ts": str(cal_end_ts),
        "max_cal_origin_ts": str(last_cal_origin),
        "last_cal_target_ts": str(last_cal_target),
        "test_start_ts": str(test_ts),
        "origin_truncation_hours": horizon,
        "target_gap_hours": int((test_ts - last_cal_target) / pd.Timedelta(hours=1)),
        "rule": "校准起点最多到 cal_end - H，因此校准分数对应的目标时间戳全部早于测试段第一个目标",
        "pass": bool(ok),
    }
    if not ok:
        raise AssertionError(f"校准与测试未隔离：{report}")
    return report


def build_records(origins: list[int], horizon: int, model: str, ts: pd.Series) -> pd.DataFrame:
    """生成预测记录骨架：真实值先留空，等回填阶段再填。"""
    frames = []
    for o in origins:
        frames.append(
            pd.DataFrame(
                {
                    "model": model,
                    "origin_ts": ts.iloc[o],
                    "target_ts": ts.iloc[o + 1 : o + 1 + horizon].to_numpy(),
                    "horizon_h": np.arange(1, horizon + 1),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def backfill_actual(
    records: pd.DataFrame, y: np.ndarray, ts: pd.Series, as_of: pd.Timestamp
) -> pd.DataFrame:
    """只回填“目标时间戳 <= as_of”的真实值，模拟真实值延迟到达。"""
    pos = {t: i for i, t in enumerate(ts.to_numpy())}
    out = records.copy()
    out["actual_value"] = np.nan

    target_mask = out["target_ts"] <= as_of
    usable = out.loc[target_mask, "target_ts"].map(pos)
    out.loc[target_mask, "actual_value"] = y[usable.to_numpy()]
    out["status"] = np.where(target_mask, "scored", "pending")
    return out
