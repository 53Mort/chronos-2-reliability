"""W6：冻结测试段主实验与 H1/H2/H3 正式判定。

⚠️ 本脚本会解锁测试段（allow_test=True），只允许在预注册流程中运行一次。
   运行后不得再根据结果调整主配置、数据范围、指标或阈值。

用法：
    .\.venv\Scripts\python.exe scripts\run_w6.py
    .\.venv\Scripts\python.exe scripts\run_w6.py --n-resamples 1000 --skip-h3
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

from backend.services import bootstrap, calibration, evaluation  # noqa: E402
from backend.services import evaluation_service as svc  # noqa: E402
from backend.services import data as data_mod, forecasting, hypotheses, monitoring  # noqa: E402

OUT = ROOT / "experiments" / "results"
COMBOS = [
    {"name": "household_h24", "dataset": "household", "horizon": 24, "primary": True},
    {"name": "household_h48", "dataset": "household", "horizon": 48, "primary": False},
    {"name": "metro_h24", "dataset": "metro", "horizon": 24, "primary": False},
]
REF_FRACTION = 0.4
INJECTION_FRACTIONS = (0.5, 0.65, 0.8)
SCENARIOS = (("mean", "均值上移"), ("variance", "方差增大"), ("both", "均值+方差同时变化"))


def _ci(values: np.ndarray, mask: np.ndarray, n_resamples: int) -> dict:
    fn = lambda idx: float(values[idx][mask[idx]].mean())  # noqa: E731
    res = bootstrap.bootstrap_ci(fn, len(values), n_resamples=n_resamples, block_len=1, seed=0)
    return {"point": round(res["point"], 4), "lo": round(res["lo"], 4), "hi": round(res["hi"], 4)}


def run_combo(combo: dict, n_resamples: int) -> dict:
    dataset, horizon = combo["dataset"], combo["horizon"]
    print(f"\n=== {combo['name']}（{dataset}, H={horizon}）===", flush=True)

    res = svc.run_segment(
        segment="test",
        horizon=horizon,
        dataset=dataset,
        allow_test=True,
        n_resamples=n_resamples,
    )
    print(f"测试起点 {res['n_origins']}，评分点 {int(res['mask'].sum())}", flush=True)
    print(res["summary"].to_string(index=False), flush=True)

    # 校准阈值来自校准段，绝不使用测试标签
    fitted = svc.fit_calibration(horizon=horizon, dataset=dataset)
    q = fitted["fitted"]["q"]
    print(
        f"校准段起点 {fitted['n_origins']}，n_cal 中位数 {int(np.median(fitted['fitted']['n_cal']))}，"
        f"样本不足 horizon 数 {int((~fitted['fitted']['sufficient']).sum())}",
        flush=True,
    )

    pred = res["preds"]["Chronos2"]
    truth, mask = res["truth"], res["mask"]
    lo_cal, hi_cal = calibration.expand(pred["q05"], pred["q95"], q)

    rows = []
    for stage, lo, hi in (("raw", pred["q05"], pred["q95"]), ("calibrated", lo_cal, hi_cal)):
        covered = ((truth >= lo) & (truth <= hi)).astype(float)
        width = hi - lo
        cov = _ci(covered, mask, n_resamples)
        wid = _ci(width, mask, n_resamples)
        score = evaluation.score_arrays(truth, pred["point"], mask, lo, hi, pred["q50"])
        rows.append(
            {
                "combo": combo["name"],
                "dataset": dataset,
                "horizon": horizon,
                "stage": stage,
                "coverage": cov["point"],
                "coverage_lo": cov["lo"],
                "coverage_hi": cov["hi"],
                "width": wid["point"],
                "width_lo": wid["lo"],
                "width_hi": wid["hi"],
                "coverage_gap": round(abs(cov["point"] - 0.90), 4),
                "pinball": score["pinball_mean"],
            }
        )

    cov_df = pd.DataFrame(rows)
    raw_row, cal_row = cov_df.iloc[0], cov_df.iloc[1]
    cov_df["gap_reduction"] = [0.0, round(float((raw_row.coverage_gap - cal_row.coverage_gap) / raw_row.coverage_gap), 4)
                               if raw_row.coverage_gap else 0.0]
    cov_df["width_increase"] = [0.0, round(float(cal_row.width / raw_row.width - 1), 4)]

    # 保存预测记录，便于逐 horizon 追溯
    rec = res["records"]
    rec.to_parquet(OUT / f"predictions_test_{combo['name']}.parquet", index=False)

    return {
        "combo": combo,
        "n_origins": res["n_origins"],
        "n_points": int(mask.sum()),
        "summary": res["summary"],
        "per_horizon": res["per_horizon"],
        "bootstrap_ci": res["bootstrap_ci"].assign(combo=combo["name"]),
        "paired_diff": res["paired_diff"].assign(combo=combo["name"]),
        "coverage": cov_df,
        "calibration": fitted["table"].assign(combo=combo["name"]),
    }


def h3_on_test(n_resamples: int) -> dict:
    """主配置（Household/H=24）的合成漂移实验，运行在测试流上。"""
    ds = data_mod.load("household")
    horizon = 24
    origins = data_mod.make_origins(
        ds, "test", horizon, stride=horizon, context=forecasting.FROZEN["context_length"], allow_test=True
    )
    n = len(origins)
    ref_slice = slice(0, int(n * REF_FRACTION))
    positions = [int(n * f) for f in INJECTION_FRACTIONS]
    print(f"\nH3 漂移实验：测试起点 {n}，参考段 {ref_slice.stop}，注入位置 {positions}", flush=True)

    runs = []
    for kind, label in SCENARIOS:
        for pos in positions:
            y_d = monitoring.drift_series(ds.y, origins[pos], kind)
            pred = forecasting.chronos_predict(y_d, ds.ts, origins, horizon)
            truth = np.stack([y_d[o + 1 : o + 1 + horizon] for o in origins])
            errs = np.abs(pred["point"] - truth).mean(axis=1)
            out = monitoring.evaluate_detection(y_d, origins, errs, pos, ref_slice, horizon)
            runs.append(
                {
                    "scenario": label,
                    "injection_ts": str(ds.ts.iloc[origins[pos]]),
                    "l1_latency_steps": out["l1_latency_steps"],
                    "l2_latency_steps": out["l2_latency_steps"],
                    "l1_false_alarm_rate": out["l1_false_alarm_rate"],
                    "l2_false_alarm_rate": out["l2_false_alarm_rate"],
                }
            )
            print(
                f"  {label} @ {ds.ts.iloc[origins[pos]]}: L1={out['l1_latency_steps']} L2={out['l2_latency_steps']}",
                flush=True,
            )

    runs_df = pd.DataFrame(runs)
    scenarios = [
        {
            "name": label,
            "l1_latency_steps": runs_df.loc[runs_df["scenario"] == label, "l1_latency_steps"].tolist(),
            "l2_latency_steps": runs_df.loc[runs_df["scenario"] == label, "l2_latency_steps"].tolist(),
        }
        for _, label in SCENARIOS
    ]
    return {"runs": runs_df, "verdict": hypotheses.evaluate_h3(scenarios, horizon=horizon)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n-resamples", type=int, default=1000)
    parser.add_argument("--skip-h3", action="store_true")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    audit = {
        "stage": "W6",
        "test_segment_used": True,
        "unlocked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": "预注册主实验：三个数据集×步长组合",
        "policy": "运行后不得根据结果调整主配置、数据范围、指标定义或判定阈值",
        "chronos_config": forecasting.FROZEN,
        "combos": [c["name"] for c in COMBOS],
    }

    results = [run_combo(c, args.n_resamples) for c in COMBOS]

    main_df = pd.concat([r["summary"].assign(combo=r["combo"]["name"]) for r in results], ignore_index=True)
    main_df.to_csv(OUT / "main_results.csv", index=False)

    cov_df = pd.concat([r["coverage"] for r in results], ignore_index=True)
    cov_df.to_csv(OUT / "coverage_results.csv", index=False)

    ci_df = pd.concat([r["bootstrap_ci"] for r in results], ignore_index=True)
    ci_df.to_csv(OUT / "bootstrap_ci.csv", index=False)

    diff_df = pd.concat([r["paired_diff"] for r in results], ignore_index=True)
    diff_df.to_csv(OUT / "paired_diff.csv", index=False)

    per_h = pd.concat([r["per_horizon"].assign(combo=r["combo"]["name"]) for r in results], ignore_index=True)
    per_h.to_csv(OUT / "per_horizon_test.csv", index=False)

    cal_tables = pd.concat([r["calibration"] for r in results], ignore_index=True)
    cal_tables.to_csv(OUT / "calibration_tables_test.csv", index=False)

    # H1：唯一主配置
    primary_cov = cov_df[(cov_df["combo"] == "household_h24") & (cov_df["stage"] == "raw")].iloc[0]
    h1 = hypotheses.evaluate_h1(float(primary_cov["coverage"]))
    h1["ci"] = [float(primary_cov["coverage_lo"]), float(primary_cov["coverage_hi"])]

    # H2：所有预注册组合按同一规则评估
    combos_for_h2 = []
    for combo in [c["name"] for c in COMBOS]:
        raw = cov_df[(cov_df["combo"] == combo) & (cov_df["stage"] == "raw")].iloc[0]
        cal = cov_df[(cov_df["combo"] == combo) & (cov_df["stage"] == "calibrated")].iloc[0]
        combos_for_h2.append(
            {
                "name": combo,
                "coverage_raw": float(raw["coverage"]),
                "coverage_cal": float(cal["coverage"]),
                "width_raw": float(raw["width"]),
                "width_cal": float(cal["width"]),
            }
        )
    h2 = hypotheses.evaluate_h2(combos_for_h2)

    h3 = {"hypothesis": "H3", "status": "skipped", "reason": "--skip-h3"}
    if not args.skip_h3:
        h3_res = h3_on_test(args.n_resamples)
        h3_res["runs"].to_csv(OUT / "drift_runs_test.csv", index=False)
        h3 = h3_res["verdict"]

    verdict = {
        "evidence_scope": "frozen_test_segment",
        "evaluated_at": audit["unlocked_at"],
        "H1": h1,
        "H2": h2,
        "H3": h3,
        "notes": [
            "H1/H2 使用点估计按预注册阈值判定，同时报告 95% block bootstrap 区间",
            "H2 只对原始覆盖率 < 0.85 的组合评估；可评估组合不足 2 个时按规则标记 undetermined",
            "H3 在测试流的合成漂移上评估，注入点与幅度在运行前固定",
        ],
    }
    (OUT / "hypotheses_final.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (OUT / "w6_meta.json").write_text(
        json.dumps({**audit, "n_resamples": args.n_resamples, "results": [
            {"combo": r["combo"]["name"], "n_origins": r["n_origins"], "n_points": r["n_points"]}
            for r in results
        ]}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    print("\n===== 测试段主结果 =====")
    print(main_df.to_string(index=False))
    print("\n===== 覆盖率（原始 vs 校准）=====")
    print(cov_df.to_string(index=False))
    print(f"\nH1: {h1['status']}  覆盖率 {h1['observed']['coverage_raw']} CI {h1['ci']}")
    print(f"H2: {h2['status']}  {h2['reason']}")
    print(f"H3: {h3.get('status')}  {h3.get('reason', '')}")
    print("\nW6 产物已写入 experiments/results/")


if __name__ == "__main__":
    main()
