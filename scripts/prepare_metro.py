"""W6：Metro Interstate Traffic Volume 预处理。

已核实的原始数据问题（UCI 492）：
- 48,204 行、小时级、目标 traffic_volume，但只有 40,575 个唯一时间戳（7,629 条重复，主要是本地时间回拨）。
- 2014-08-08 ~ 2015-06-11 存在连续 7,386 小时（约 10 个月）无观测。
- 其余缺口绝大多数很短（中位数 1 小时，p95 4 小时）。

处理规则（在查看任何测试指标前固定）：
1. 重复时间戳按均值聚合。
2. 只保留大断档之后的连续区间，不对 10 个月空缺做插值（避免制造 7,386 个伪观测）。
3. 区间内部缺口全部时间线性插值，所有插值点标记 is_imputed，评分时剔除。
4. 按时间顺序 50/15/15/20 切分。

输出：
    data/interim/metro_clean.parquet
    experiments/configs/splits_metro.json
"""

from __future__ import annotations

import gzip
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_ZIP = ROOT / "data" / "raw" / "metro_traffic.zip"
OUT_DATA = ROOT / "data" / "interim" / "metro_clean.parquet"
OUT_SPLITS = ROOT / "experiments" / "configs" / "splits_metro.json"
TARGET = "traffic_volume"
RATIOS = {"train": 0.50, "val": 0.15, "cal": 0.15, "test": 0.20}
MIN_GAP_HOURS = 720  # 只对大断档（≥30 天）做裁剪


def load_raw() -> pd.Series:
    with zipfile.ZipFile(RAW_ZIP) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv.gz"))
        with gzip.open(z.open(name)) as f:
            df = pd.read_csv(f)
    df["date_time"] = pd.to_datetime(df["date_time"])
    return df.groupby("date_time")[TARGET].mean().sort_index()


def main() -> None:
    s = load_raw()
    dup_extra = 48204 - len(s)

    full = pd.date_range(s.index.min(), s.index.max(), freq="h")
    s = s.reindex(full)

    na = s.isna().to_numpy()
    runs, i = [], 0
    while i < len(na):
        if na[i]:
            j = i
            while j < len(na) and na[j]:
                j += 1
            runs.append((i, j - 1, j - i))
            i = j
        else:
            i += 1
    big = max(runs, key=lambda r: r[2])
    trim_start = big[1] + 1
    trimmed = s.iloc[trim_start:]
    print(f"原始唯一时间戳 {len(s)}，重复行 {dup_extra}，最大断档 {big[2]} 小时")
    print(f"裁剪后起点 {trimmed.index[0]}（丢弃 {trim_start} 小时，含 10 个月断档）")

    raw_missing = trimmed.isna()
    filled = trimmed.interpolate(method="time", limit_area="inside")
    is_imputed = raw_missing & filled.notna()
    print(
        f"裁剪后 {len(filled)} 行，插值 {int(is_imputed.sum())} 点"
        f"（{is_imputed.mean():.2%}），剩余缺失 {int(filled.isna().sum())}"
    )

    df = pd.DataFrame({"timestamp": filled.index, "y": filled.to_numpy(), "is_imputed": is_imputed.to_numpy()})
    n = len(df)
    bounds = np.cumsum([0] + [int(n * r) for r in RATIOS.values()])
    bounds[-1] = n
    idx = {name: (int(bounds[i]), int(bounds[i + 1])) for i, name in enumerate(RATIOS)}

    segments = {}
    for name, (a, b) in idx.items():
        seg = df.iloc[a:b]
        segments[name] = {
            "row_start": a,
            "row_end_exclusive": b,
            "n_rows": int(b - a),
            "start_ts": str(seg["timestamp"].iloc[0]),
            "end_ts": str(seg["timestamp"].iloc[-1]),
            "n_imputed": int(seg["is_imputed"].sum()),
            "n_missing": int(seg["y"].isna().sum()),
        }

    H = 24
    context = 2048
    y = df["y"].to_numpy()
    imp = df["is_imputed"].to_numpy()
    for name, (a, b) in idx.items():
        origins = [
            o
            for o in range(a, b - H, H)
            if o - context + 1 >= 0
            and np.isfinite(y[o - context + 1 : o + 1]).all()
            and np.isfinite(y[o + 1 : o + 1 + H]).all()
            and not imp[o + 1 : o + 1 + H].any()
        ]
        segments[name]["usable_origins_h24"] = len(origins)

    cal_end = pd.Timestamp(segments["cal"]["end_ts"])
    test_start = pd.Timestamp(segments["test"]["start_ts"])
    max_cal_origin = cal_end - pd.Timedelta(hours=48)
    splits = {
        "dataset": "UCI Metro Interstate Traffic Volume",
        "target": TARGET,
        "frequency": "1h",
        "ratios": RATIOS,
        "n_rows": n,
        "segments": segments,
        "preprocessing": {
            "duplicate_timestamps_aggregated": int(dup_extra),
            "trimmed_before": str(s.index[0]),
            "trimmed_after": str(trimmed.index[0]),
            "trim_rule": "剔除 2014-08-08~2015-06-11 的 10 个月连续断档及其之前的数据",
            "gap_rule": "裁剪区间内部缺口全部时间线性插值，标记 is_imputed，评分时剔除",
            "imputed_points": int(is_imputed.sum()),
            "unfilled_missing": int(filled.isna().sum()),
        },
        "leakage_guard": {
            "required_purge_hours": 48,
            "cal_segment_end_ts": str(cal_end),
            "test_segment_start_ts": str(test_start),
            "max_cal_origin_ts": str(max_cal_origin),
            "pass": bool(max_cal_origin < test_start),
        },
    }

    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT_DATA, index=False)
    OUT_SPLITS.write_text(json.dumps(splits, ensure_ascii=False, indent=2), encoding="utf-8")

    for name, info in segments.items():
        print(
            f"  {name:5s} {info['start_ts']} ~ {info['end_ts']} rows={info['n_rows']:6d} "
            f"imputed={info['n_imputed']:4d} missing={info['n_missing']:3d} "
            f"origins(H24)={info['usable_origins_h24']}"
        )
    print(f"已写出 {OUT_DATA.name} / {OUT_SPLITS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
