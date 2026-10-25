"""W5：静态校准评估 + L1/L2 可靠性监测 + 预注册判定（dry-run）。

重要边界：测试段仍然不打开。本脚本产出的 H1/H2/H3 状态均为
“validation_dry_run”证据，正式判定在 W6 用冻结测试段给出。

用法：
    .\.venv\Scripts\python.exe scripts\run_w5.py
    .\.venv\Scripts\python.exe scripts\run_w5.py --n-resamples 300 --max-origins 60
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import db  # noqa: E402
from backend.services import bootstrap, calibration, evaluation_service as svc  # noqa: E402
from backend.services import data as data_mod, forecasting, hypotheses, monitoring  # noqa: E402

OUT = ROOT / "experiments" / "results"
FIT_FRACTION = 0.6
REF_FRACTION = 0.4
INJECTION_FRACTIONS = (0.5, 0.65, 0.8)
SCENARIOS = (("mean", "均值上移"), ("variance", "方差增大"), ("both", "均值+方差同时变化"))


def calibration_eval(horizon: int, n_resamples: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    fit = svc.fit_calibration(horizon=horizon)
    pred, truth, mask, scores = fit["pred"], fit["truth"], fit["mask"], fit["scores"]
    cut = int(fit["n_origins"] * FIT_FRACTION)

    fitted = calibration.fit_thresholds(scores[:cut], alpha=0.10, min_samples=100)
    lo, hi = calibration.expand(pred["q05"][cut:], pred["q95"][cut:], fitted["q"])

    t_eval, m_eval = truth[cut:], mask[cut:]
    raw_lo, raw_hi = pred["q05"][cut:], pred["q95"][cut:]
    covered_raw = (t_eval >= raw_lo) & (t_eval <= raw_hi)
    covered_cal = (t_eval >= lo) & (t_eval <= hi)
    width_raw = raw_hi - raw_lo
    width_cal = hi - lo

    rows = []
    for stage, cov_arr, wid_arr in (
        ("raw", covered_raw, width_raw),
        ("calibrated", covered_cal, width_cal),
    ):
        cov_fn = lambda idx, a=cov_arr: float(a[idx][m_eval[idx]].mean())  # noqa: E731
        wid_fn = lambda idx, a=wid_arr: float(a[idx][m_eval[idx]].mean())  # noqa: E731
        cov = bootstrap.bootstrap_ci(cov_fn, len(t_eval), n_resamples=n_resamples, block_len=1, seed=0)
        wid = bootstrap.bootstrap_ci(wid_fn, len(t_eval), n_resamples=n_resamples, block_len=1, seed=0)
        rows.append(
            {
                "stage": stage,
                "coverage": round(cov["point"], 4),
                "coverage_lo": round(cov["lo"], 4),
                "coverage_hi": round(cov["hi"], 4),
                "width": round(wid["point"], 4),
                "width_lo": round(wid["lo"], 4),
                "width_hi": round(wid["hi"], 4),
                "n_points": int(m_eval.sum()),
            }
        )

    result = pd.DataFrame(rows)
    gap_raw = abs(result.loc[0, "coverage"] - 0.90)
    gap_cal = abs(result.loc[1, "coverage"] - 0.90)
    result["coverage_gap"] = [round(gap_raw, 4), round(gap_cal, 4)]
    result["gap_reduction"] = [0.0, round(float((gap_raw - gap_cal) / gap_raw), 4) if gap_raw else 0.0]
    result["width_increase"] = [0.0, round(float(result.loc[1, "width"] / result.loc[0, "width"] - 1), 4)]

    full = calibration.fit_thresholds(scores, alpha=0.10, min_samples=100)
    table = pd.DataFrame(
        {
            "horizon": np.arange(1, horizon + 1),
            "n_cal": full["n_cal"],
            "k": full["k"],
            "q": np.round(full["q"], 4),
            "sufficient": full["sufficient"],
            "enough_for_stable": full["enough_for_stable"],
        }
    )
    return result, table


def drift_experiments(horizon: int, max_origins: int | None) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    ds = data_mod.load()
    origins = data_mod.make_origins(
        ds, "val", horizon, stride=horizon, context=forecasting.FROZEN["context_length"],
        max_origins=max_origins,
    )
    n = len(origins)
    ref_cut = int(n * REF_FRACTION)
    ref_slice = slice(0, ref_cut)
    positions = [int(n * f) for f in INJECTION_FRACTIONS]
    print(f"漂移回放：起点 {n} 个，参考段 {ref_cut} 个，注入位置 {positions}", flush=True)

    runs, events = [], []
    for kind, label in SCENARIOS:
        for pos in positions:
            injection_idx = origins[pos]
            y_d = monitoring.drift_series(ds.y, injection_idx, kind)
            pred = forecasting.chronos_predict(y_d, ds.ts, origins, horizon)
            truth = np.stack([y_d[o + 1 : o + 1 + horizon] for o in origins])
            errs = np.abs(pred["point"] - truth).mean(axis=1)

            res = monitoring.evaluate_detection(y_d, origins, errs, pos, ref_slice, horizon)
            runs.append(
                {
                    "scenario": label,
                    "kind": kind,
                    "injection_ts": str(ds.ts.iloc[injection_idx]),
                    "injection_origin_pos": pos,
                    "l1_detected": res["l1_detected"],
                    "l2_detected": res["l2_detected"],
                    "l1_latency_steps": res["l1_latency_steps"],
                    "l2_latency_steps": res["l2_latency_steps"],
                    "l1_latency_origins": res["l1_latency_origins"],
                    "l2_latency_origins": res["l2_latency_origins"],
                    "l1_threshold": res["l1_threshold"],
                    "l2_threshold": res["l2_threshold"],
                    "l1_false_alarm_rate": res["l1_false_alarm_rate"],
                    "l2_false_alarm_rate": res["l2_false_alarm_rate"],
                }
            )

            for layer, detected, stat_arr, thr, lat in (
                ("L1", res["l1_detected"], res["l1_stats"], res["l1_threshold"], res["l1_latency_steps"]),
                ("L2", res["l2_detected"], res["l2_stats"], res["l2_threshold"], res["l2_latency_steps"]),
            ):
                if not detected:
                    continue
                hit = monitoring.first_exceedance(stat_arr, thr, pos)
                events.append(
                    {
                        "layer": layer,
                        "scenario": label,
                        "event_ts": str(ds.ts.iloc[origins[hit]]),
                        "statistic": round(float(stat_arr[hit]), 4),
                        "threshold": round(float(thr), 4),
                        "latency_steps": lat,
                        "detail": f"起点 {origins[hit]}，检测延迟 {lat} 步",
                    }
                )
            print(
                f"  {label} @ {ds.ts.iloc[injection_idx]}: "
                f"L1={res['l1_latency_steps']} L2={res['l2_latency_steps']} steps",
                flush=True,
            )

    runs_df = pd.DataFrame(runs)
    summary_rows = []
    for _, label in SCENARIOS:
        sub = runs_df[runs_df["scenario"] == label]
        summary_rows.append(
            {
                "scenario": label,
                "repeats": len(sub),
                "l1_detected": int(sub["l1_detected"].sum()),
                "l2_detected": int(sub["l2_detected"].sum()),
                "l1_median_steps": sub["l1_latency_steps"].median(),
                "l2_median_steps": sub["l2_latency_steps"].median(),
                "l1_false_alarm_mean": round(float(sub["l1_false_alarm_rate"].mean()), 4),
                "l2_false_alarm_mean": round(float(sub["l2_false_alarm_rate"].mean()), 4),
            }
        )
    return runs_df, pd.DataFrame(summary_rows), events


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=24)
    parser.add_argument("--n-resamples", type=int, default=1000)
    parser.add_argument("--max-origins", type=int, default=None)
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    db.init_db()

    print("=== 1/3 校准评估（校准段内部时间切分，dry-run）===", flush=True)
    cal_df, cal_table = calibration_eval(args.horizon, args.n_resamples)
    cal_df.to_csv(OUT / "w5_calibration_eval.csv", index=False)
    cal_table.to_csv(OUT / "w5_calibration_table.csv", index=False)
    print(cal_df.to_string(index=False))
    print(
        f"样本偏少 horizon 数：{int((~cal_table['enough_for_stable']).sum())}；"
        f"n_cal 中位数 {int(cal_table['n_cal'].median())}",
        flush=True,
    )

    print("\n=== 2/3 合成漂移回放（验证段）===", flush=True)
    runs_df, summary_df, events = drift_experiments(args.horizon, args.max_origins)
    runs_df.to_csv(OUT / "w5_drift_runs.csv", index=False)
    summary_df.to_csv(OUT / "w5_drift_summary.csv", index=False)
    print(summary_df.to_string(index=False), flush=True)

    db.clear_monitoring_events()
    for ev in events:
        db.insert_monitoring_event(ev)
    print(f"已写入 {len(events)} 条 L1/L2 事件", flush=True)

    print("\n=== 3/3 预注册判定（仅 dry-run 证据）===", flush=True)
    w3 = pd.read_csv(OUT / "w3_metrics_summary.csv")
    val_cov = float(w3.loc[w3["model"] == "Chronos2", "coverage"].iloc[0])

    h1 = hypotheses.evaluate_h1(val_cov)
    h2 = hypotheses.evaluate_h2(
        [
            {
                "name": "household/h=24 (cal-segment dry-run)",
                "coverage_raw": float(cal_df.loc[0, "coverage"]),
                "coverage_cal": float(cal_df.loc[1, "coverage"]),
                "width_raw": float(cal_df.loc[0, "width"]),
                "width_cal": float(cal_df.loc[1, "width"]),
            }
        ]
    )
    h3 = hypotheses.evaluate_h3(
        [
            {
                "name": label,
                "l1_latency_steps": runs_df.loc[runs_df["scenario"] == label, "l1_latency_steps"].tolist(),
                "l2_latency_steps": runs_df.loc[runs_df["scenario"] == label, "l2_latency_steps"].tolist(),
            }
            for _, label in SCENARIOS
        ],
        horizon=args.horizon,
    )
    preview = {
        "evidence_scope": "validation_dry_run",
        "formal_verdict": "pending_test_segment_W6",
        "note": "本节状态由验证段/校准段内部切分得到，仅用于检查判定代码是否按规则工作，不是论文结论",
        "horizon": args.horizon,
        "H1": {**h1, "evidence": "验证段原始覆盖率"},
        "H2": {
            **h2,
            "evidence": "仅 1 个组合进入评估，按预注册规则必然为 undetermined",
        },
        "H3": {**h3, "evidence": "验证段合成漂移，3 场景 × 3 个注入起点"},
    }
    (OUT / "w5_hypotheses_preview.json").write_text(
        json.dumps(preview, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"H1: {h1['status']}  H2: {h2['status']}  H3: {h3['status']}")
    print(h3["reason"])

    meta = {
        "stage": "W5",
        "horizon": args.horizon,
        "test_segment_used": False,
        "calibration_dry_run_fit_fraction": FIT_FRACTION,
        "monitoring": {
            "l1_window_hours": monitoring.WINDOW,
            "l2_rolling_origins": monitoring.ROLLING_K,
            "fpr_target": monitoring.FPR_TARGET,
            "reference_fraction": REF_FRACTION,
            "injection_fractions": list(INJECTION_FRACTIONS),
            "scenarios": [label for _, label in SCENARIOS],
        },
        "outputs": [
            "w5_calibration_eval.csv",
            "w5_calibration_table.csv",
            "w5_drift_runs.csv",
            "w5_drift_summary.csv",
            "w5_hypotheses_preview.json",
        ],
    }
    (OUT / "w5_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nW5 产物已写入 experiments/results/")


if __name__ == "__main__":
    main()
