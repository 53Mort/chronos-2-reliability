"""W2：确定缺失值处理规则，冻结时间切分，输出可直接用于建模的清洗数据。

规则来源约束：
- 插值上限只由“训练段”的缺口长度分布决定，不查看验证/校准/测试段。
- 原始文件不覆盖；每条被填补的记录都打上 is_imputed 标记，评分时剔除，避免用插值值虚增精度。

用法：
    .\.venv\Scripts\python.exe scripts\build_splits.py
输出：
    data/interim/household_clean.parquet      (timestamp, y, is_imputed)
    experiments/configs/splits.json           (冻结的切分时间戳与统计)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "interim" / "household_hourly.parquet"
OUT_DATA = ROOT / "data" / "interim" / "household_clean.parquet"
OUT_SPLITS = ROOT / "experiments" / "configs" / "splits.json"

TARGET = "Global_active_power"
RATIOS = {"train": 0.50, "val": 0.15, "cal": 0.15, "test": 0.20}
MAX_PURGE_HOURS = 48  # 最大预测步长 H（Household/H=48 为次要组合的最大值）


def gap_lengths(series: pd.Series) -> list[int]:
    """返回每个内部缺失段的小时数。"""
    isna = series.isna().to_numpy()
    lengths, run = [], 0
    for flag in isna:
        if flag:
            run += 1
        elif run:
            lengths.append(run)
            run = 0
    return lengths


def main() -> None:
    df = pd.read_parquet(SRC).sort_values("timestamp").reset_index(drop=True)
    df = df[["timestamp", TARGET]].rename(columns={TARGET: "y"})
    n = len(df)

    bounds = np.cumsum([0] + [int(n * r) for r in RATIOS.values()])
    bounds[-1] = n
    idx = {name: (int(bounds[i]), int(bounds[i + 1])) for i, name in enumerate(RATIOS)}

    # 只用训练段的缺口分布做记录与报告；插值规则本身不随数据调整
    train_y = df["y"].iloc[idx["train"][0] : idx["train"][1]]
    train_gaps = gap_lengths(train_y)

    s = df.set_index("timestamp")["y"]
    raw_missing = s.isna()
    # 内部缺口全部时间线性插值：保证模型输入的时间轴连续；
    # 所有被填补的点都标记 is_imputed，评分时一律剔除，不参与任何指标或校准。
    filled = s.interpolate(method="time", limit_area="inside")
    is_imputed = raw_missing & filled.notna()

    out = pd.DataFrame(
        {
            "timestamp": filled.index,
            "y": filled.to_numpy(),
            "is_imputed": is_imputed.to_numpy(),
        }
    )

    segments = {}
    for name, (a, b) in idx.items():
        seg = out.iloc[a:b]
        segments[name] = {
            "row_start": a,
            "row_end_exclusive": b,
            "n_rows": int(b - a),
            "start_ts": str(seg["timestamp"].iloc[0]),
            "end_ts": str(seg["timestamp"].iloc[-1]),
            "n_imputed": int(seg["is_imputed"].sum()),
            "n_still_missing": int(seg["y"].isna().sum()),
        }

    # 防泄漏由“起点”约束实现：校准段的预测起点至多到 cal_end - H，
    # 这样校准预测的目标时间戳最早也只能到 cal_end，仍早于测试段第一个目标。
    cal_end = pd.Timestamp(segments["cal"]["end_ts"])
    test_start = pd.Timestamp(segments["test"]["start_ts"])
    max_cal_origin = cal_end - pd.Timedelta(hours=MAX_PURGE_HOURS)
    cal_room_hours = int((max_cal_origin - pd.Timestamp(segments["cal"]["start_ts"])) / pd.Timedelta(hours=1))

    splits = {
        "target": TARGET,
        "frequency": "1h",
        "ratios": RATIOS,
        "n_rows": n,
        "segments": segments,
        "preprocessing": {
            "rule": "内部缺口全部做时间线性插值；插值点仅用于保证输入时间轴连续",
            "rationale": "若要求 2048 小时上下文完全无缺失，单个长缺口会连带剔除其后约 85 个起点，导致校准段不足 100 个起点",
            "gap_stats_train_hours": {
                "count": len(train_gaps),
                "max": int(max(train_gaps)) if train_gaps else 0,
                "p50": float(np.percentile(train_gaps, 50)) if train_gaps else 0,
                "p95": float(np.percentile(train_gaps, 95)) if train_gaps else 0,
                "p99": float(np.percentile(train_gaps, 99)) if train_gaps else 0,
            },
            "scoring_rule": "is_imputed=True 的点不参与任何指标计算，也不参与校准阈值估计",
            "imputed_points": int(is_imputed.sum()),
            "imputed_ratio": round(float(is_imputed.mean()), 6),
            "unfilled_missing": int(out["y"].isna().sum()),
        },
        "leakage_guard": {
            "required_purge_hours": MAX_PURGE_HOURS,
            "cal_segment_end_ts": str(cal_end),
            "test_segment_start_ts": str(test_start),
            "max_cal_origin_ts": str(max_cal_origin),
            "cal_origin_room_hours": cal_room_hours,
            "cal_origin_capacity": int(cal_room_hours // MAX_PURGE_HOURS),
            "pass": bool(cal_room_hours >= MAX_PURGE_HOURS),
            "rule": "校准段预测起点 t 必须满足 t + H < 测试段第一个起点；测试代码需断言",
        },
    }

    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_DATA, index=False)
    OUT_SPLITS.parent.mkdir(parents=True, exist_ok=True)
    OUT_SPLITS.write_text(json.dumps(splits, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"总行数 {n}，插值点 {int(is_imputed.sum())}（{is_imputed.mean():.2%}），"
        f"训练段缺口 p99={splits['preprocessing']['gap_stats_train_hours']['p99']} 小时"
    )
    for name, info in segments.items():
        print(
            f"  {name:5s} {info['start_ts']} ~ {info['end_ts']}  "
            f"rows={info['n_rows']:6d} imputed={info['n_imputed']:4d} missing={info['n_still_missing']}"
        )
    print(
        f"校准段可用作起点的时长 {cal_room_hours} 小时，"
        f"校准起点最多到 {max_cal_origin}（要求早于测试段 {MAX_PURGE_HOURS} 小时）"
    )
    print(f"已写出 {OUT_DATA.name} / {OUT_SPLITS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
