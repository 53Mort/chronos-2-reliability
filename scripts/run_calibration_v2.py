"""校准 v2：相位感知的静态校准（post-hoc 分析，不替换 W6 冻结结论）。

对比四种区间（同一批冻结测试起点、同一模型预测）：
    raw                 原始 90% 区间
    v1_frozen           W6 正式结果里的逐 horizon q（校准段 stride=H，起点 11:00）
    v1_hourly_marginal  逐小时校准起点、仍只按 horizon 取边际 q（隔离“样本变多”的影响）
    v2_phase            逐小时校准起点 + 按（horizon, 目标钟点）分桶（本次改进）

用法：
    .\.venv\Scripts\python.exe scripts\run_calibration_v2.py
    .\.venv\Scripts\python.exe scripts\run_calibration_v2.py --combos household_h24
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services import bootstrap, calibration, calibration_v2  # noqa: E402
from backend.services import data as data_mod, forecasting  # noqa: E402

OUT = ROOT / "experiments" / "results"
COMBOS = [
    {"name": "household_h24", "dataset": "household", "horizon": 24},
    {"name": "household_h48", "dataset": "household", "horizon": 48},
    {"name": "metro_h24", "dataset": "metro", "horizon": 24},
]
CHUNK = 400
METHODS = ("raw", "v1_frozen", "v1_hourly_marginal", "v2_phase")


def _ci(values: np.ndarray, mask: np.ndarray, n_resamples: int) -> dict:
    fn = lambda idx: float(values[idx][mask[idx]].mean())  # noqa: E731
    res = bootstrap.bootstrap_ci(fn, len(values), n_resamples=n_resamples, block_len=1, seed=0)
    return {"point": round(res["point"], 4), "lo": round(res["lo"], 4), "hi": round(res["hi"], 4)}


def load_test(combo: str) -> dict:
    """从 W6 落盘的测试预测重建矩阵，保证与主实验完全一致。"""
    df = pd.read_parquet(OUT / f"predictions_test_{combo}.parquet")
    df = df[df["model"] == "Chronos2"].copy()
    df["origin_ts"] = df["origin_ts"].astype(str)
    df["target_ts"] = pd.to_datetime(df["target_ts"])
    df = df.sort_values(["origin_ts", "horizon_h"]).reset_index(drop=True)

    origins = df["origin_ts"].drop_duplicates().tolist()
    pos = {o: i for i, o in enumerate(origins)}
    n, horizon = len(origins), int(df["horizon_h"].max())
    cols = df["origin_ts"].map(pos).to_numpy()
    rows = df["horizon_h"].to_numpy() - 1

    def grid(values, dtype=float, fill=np.nan):
        arr = np.full((n, horizon), fill, dtype=dtype)
        arr[cols, rows] = values
        return arr

    scored = (~df["is_imputed"].to_numpy(dtype=bool)) & (df["status"] == "scored").to_numpy()
    return {
        "n_origins": n,
        "horizon": horizon,
        "truth": grid(df["actual_value"].to_numpy(dtype=float)),
        "lo": grid(df["q05"].to_numpy(dtype=float)),
        "hi": grid(df["q95"].to_numpy(dtype=float)),
        "mask": grid(scored, dtype=bool, fill=False),
        "hours": grid(df["target_ts"].dt.hour.to_numpy(), dtype=int, fill=0),
        "origin_hours": pd.to_datetime(origins).hour.to_numpy(),
    }


def predict_chunked(y, ts, origins: list[int], horizon: int) -> dict:
    parts = [
        forecasting.chronos_predict(y, ts, origins[i : i + CHUNK], horizon)
        for i in range(0, len(origins), CHUNK)
    ]
    return {key: np.concatenate([p[key] for p in parts], axis=0) for key in parts[0]}


def score_interval(test: dict, lo: np.ndarray, hi: np.ndarray, n_resamples: int) -> dict:
    mask = test["mask"]
    covered = np.where(mask, ((test["truth"] >= lo) & (test["truth"] <= hi)).astype(float), np.nan)
    width = np.where(mask, hi - lo, np.nan)
    cov, wid = _ci(covered, mask, n_resamples), _ci(width, mask, n_resamples)
    return {
        "coverage": cov["point"],
        "coverage_lo": cov["lo"],
        "coverage_hi": cov["hi"],
        "coverage_gap": round(abs(cov["point"] - 0.90), 4),
        "width": wid["point"],
        "width_lo": wid["lo"],
        "width_hi": wid["hi"],
        "_covered": covered,
        "_width": width,
    }


def run_combo(combo: dict, n_resamples: int) -> dict:
    name, dataset, horizon = combo["name"], combo["dataset"], combo["horizon"]
    print(f"\n=== {name}：逐小时校准起点拟合 ===", flush=True)
    ds = data_mod.load(dataset)
    cal_origins = data_mod.make_origins(
        ds, "cal", horizon, stride=1, context=forecasting.FROZEN["context_length"]
    )
    print(f"校准起点 {len(cal_origins)}（stride=1）", flush=True)

    pred = predict_chunked(ds.y, ds.ts, cal_origins, horizon)
    cal_truth = np.stack([ds.y[o + 1 : o + 1 + horizon] for o in cal_origins])
    cal_mask = np.stack([~ds.is_imputed[o + 1 : o + 1 + horizon] for o in cal_origins])
    scores = calibration.conformal_scores(pred["q05"], pred["q95"], cal_truth)
    scores = np.where(cal_mask, scores, np.nan)
    hours = calibration_v2.target_hours(ds.ts, cal_origins, horizon)

    fitted = calibration_v2.fit_phase_thresholds(scores, hours, alpha=0.10, min_samples=100)
    print(
        f"桶样本量 min/median/max = {fitted['n_cal'].min()}/{int(np.median(fitted['n_cal']))}/{fitted['n_cal'].max()}，"
        f"兜底桶 {int(fitted['used_fallback'].sum())}/{fitted['used_fallback'].size}",
        flush=True,
    )

    test = load_test(name)
    v1_table = pd.read_csv(OUT / "calibration_tables_test.csv")
    v1_q = v1_table.loc[v1_table["combo"] == name].sort_values("horizon")["q"].to_numpy(dtype=float)

    lo_v1, hi_v1 = calibration.expand(test["lo"], test["hi"], v1_q)
    lo_mg, hi_mg = calibration.expand(test["lo"], test["hi"], fitted["q_marginal"])
    lo_v2, hi_v2 = calibration_v2.expand_phase(test["lo"], test["hi"], test["hours"], fitted["q"])

    intervals = {
        "raw": (test["lo"], test["hi"]),
        "v1_frozen": (lo_v1, hi_v1),
        "v1_hourly_marginal": (lo_mg, hi_mg),
        "v2_phase": (lo_v2, hi_v2),
    }
    scored = {m: score_interval(test, *iv, n_resamples) for m, iv in intervals.items()}

    rows, per_h_rows, by_hour_rows = [], [], []
    raw_cov = scored["raw"]["coverage"]
    raw_width = scored["raw"]["width"]
    for method in METHODS:
        s = scored[method]
        rows.append(
            {
                "combo": name,
                "dataset": dataset,
                "horizon": horizon,
                "method": method,
                "coverage": s["coverage"],
                "coverage_lo": s["coverage_lo"],
                "coverage_hi": s["coverage_hi"],
                "coverage_gap": s["coverage_gap"],
                "width": s["width"],
                "width_lo": s["width_lo"],
                "width_hi": s["width_hi"],
                "gap_reduction": round(
                    (abs(raw_cov - 0.90) - abs(s["coverage"] - 0.90)) / abs(raw_cov - 0.90), 4
                )
                if abs(raw_cov - 0.90) > 1e-12
                else 0.0,
                "width_increase": round(s["width"] / raw_width - 1, 4),
            }
        )

    for h in range(horizon):
        m = test["mask"][:, h]
        if not m.any():
            continue
        per_h_rows.append(
            {
                "combo": name,
                "horizon": h + 1,
                "target_hour": int(test["hours"][m, h][0]),
                "raw_coverage": round(float(scored["raw"]["_covered"][m, h].mean()), 4),
                "v1_coverage": round(float(scored["v1_frozen"]["_covered"][m, h].mean()), 4),
                "v2_coverage": round(float(scored["v2_phase"]["_covered"][m, h].mean()), 4),
                "raw_width": round(float(scored["raw"]["_width"][m, h].mean()), 4),
                "v1_width": round(float(scored["v1_frozen"]["_width"][m, h].mean()), 4),
                "v2_width": round(float(scored["v2_phase"]["_width"][m, h].mean()), 4),
                "q_v1": round(float(v1_q[h]), 4),
                "q_v2": round(float(fitted["q"][h][int(test["hours"][m, h][0])]), 4),
                "n_cal_bucket": int(fitted["n_cal"][h][int(test["hours"][m, h][0])]),
            }
        )

    for hour in range(24):
        m = test["mask"] & (test["hours"] == hour)
        if not m.any():
            continue
        by_hour_rows.append(
            {
                "combo": name,
                "target_hour": hour,
                "n": int(m.sum()),
                "raw_coverage": round(float(scored["raw"]["_covered"][m].mean()), 4),
                "v1_coverage": round(float(scored["v1_frozen"]["_covered"][m].mean()), 4),
                "v2_coverage": round(float(scored["v2_phase"]["_covered"][m].mean()), 4),
            }
        )

    print(pd.DataFrame(rows)[["method", "coverage", "width", "width_increase"]].to_string(index=False), flush=True)

    return {
        "combo": name,
        "rows": rows,
        "per_horizon": pd.DataFrame(per_h_rows),
        "by_hour": pd.DataFrame(by_hour_rows),
        "meta": {
            "combo": name,
            "dataset": dataset,
            "horizon": horizon,
            "cal_origins": len(cal_origins),
            "cal_origin_hours": sorted({int(t.hour) for t in pd.to_datetime(ds.ts.iloc[cal_origins])}),
            "test_origins": test["n_origins"],
            "test_origin_hours": sorted({int(x) for x in test["origin_hours"]}),
            "bucket_n_min": int(fitted["n_cal"].min()),
            "bucket_n_median": int(np.median(fitted["n_cal"])),
            "bucket_n_max": int(fitted["n_cal"].max()),
            "fallback_buckets": int(fitted["used_fallback"].sum()),
            "buckets_below_min": int((~fitted["enough_for_stable"]).sum()),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--combos", default=",".join(c["name"] for c in COMBOS))
    parser.add_argument("--n-resamples", type=int, default=1000)
    args = parser.parse_args()

    wanted = [x.strip() for x in args.combos.split(",") if x.strip()]
    combos = [c for c in COMBOS if c["name"] in wanted]
    if not combos:
        print(f"没有匹配的组合：{wanted}")
        return 2

    OUT.mkdir(parents=True, exist_ok=True)
    results = [run_combo(c, args.n_resamples) for c in combos]

    comparison = pd.DataFrame([row for r in results for row in r["rows"]])
    comparison.to_csv(OUT / "calibration_v2_comparison.csv", index=False)
    pd.concat([r["per_horizon"] for r in results], ignore_index=True).to_csv(
        OUT / "calibration_v2_per_horizon.csv", index=False
    )
    pd.concat([r["by_hour"] for r in results], ignore_index=True).to_csv(
        OUT / "calibration_v2_by_hour.csv", index=False
    )

    meta = {
        "stage": "posthoc_calibration_v2",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": "修复校准段与测试段起点时刻不一致导致的逐 horizon 覆盖塌陷（failure_analysis F1）",
        "policy": "不替换 W6 冻结主结果；仅作为事后改进对照，论文中须标注 post-hoc",
        "method": {
            "calibration_origins": "stride=1（逐小时）",
            "buckets": "（horizon, 目标钟点），24 个钟点",
            "quantile_rule": "k = ceil((n_cal + 1) * (1 - alpha))，alpha=0.10",
            "fallback": "桶样本不足时退回该 horizon 的边际 q",
        },
        "caveat": "逐小时起点高度重叠，桶内样本不独立；q 仅作经验分位数解释，不主张有限样本覆盖保证",
        "combos": [r["meta"] for r in results],
    }
    (OUT / "calibration_v2_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\n===== 四法对比（冻结测试段）=====")
    print(comparison.to_string(index=False))
    print("\n产物：calibration_v2_comparison.csv / calibration_v2_per_horizon.csv / calibration_v2_by_hour.csv / calibration_v2_meta.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
