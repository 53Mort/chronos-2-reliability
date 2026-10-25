"""监测 v2：小时级 L1 + 更多注入点，重新检验“能否比 L2 更早预警”。

这是对 W6 的 H3（not_supported）的事后整改，**不修改 H3 的原判定**，而是提出并检验
一个新的、可证伪的假设 H3'：

    H3'：在合成突变漂移上，主变体 L1（window6，6 小时窗口、逐小时评估）
         能在 12 小时内检出，且明显早于基于回填误差的 L2。
    单场景成立条件（两条都要满足）：
      (a) window6 在 ≥80% 的注入点上 12 小时内检出，参考期误报率 ≤ 5%；
      (b) 同一批注入上，L2 的中位延迟 ≥ 24 小时或未检出率 ≥ 50%。
    总体：≥2/3 场景成立则 H3' 支持。

设计（运行前固定）：
- 注入点 10 个（测试段 50%–95%，均匀取值），幅度与 W6 相同（均值 +1.5σ，方差 ×1.8）；
- L1 逐小时评估，延迟以“小时”计，不再被 stride=24 量化；
- L2 的延迟按“该起点的真实值全部到齐”计，即 origins[i] + H；
- 四个 L1 变体全部报告，window6 为主变体，其余为敏感性；不在看到结果后改主变体。

用法：
    .\.venv\Scripts\python.exe scripts\run_monitoring_v2.py
    .\.venv\Scripts\python.exe scripts\run_monitoring_v2.py --limit 3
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

from backend.services import data as data_mod, forecasting, monitoring, monitoring_v2  # noqa: E402

OUT = ROOT / "experiments" / "results"
HORIZON = 24
REF_FRACTION = 0.40
INJECTION_FRACTIONS = tuple(round(0.50 + 0.05 * i, 2) for i in range(10))
SCENARIOS = (("mean", "均值上移"), ("variance", "方差增大"), ("both", "均值+方差同时变化"))
PRIMARY = monitoring_v2.PRIMARY_VARIANT
LEAD_TARGET_HOURS = 12
L2_SLOW_HOURS = 24


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 个注入点（调试用，不写入正式结论）")
    args = parser.parse_args()

    ds = data_mod.load("household")
    test_start, test_end = ds.bounds("test")
    origins = data_mod.make_origins(
        ds, "test", HORIZON, stride=HORIZON, context=forecasting.FROZEN["context_length"], allow_test=True
    )
    ref_end = test_start + int(REF_FRACTION * (test_end - test_start))
    ref_origins_end = sum(1 for o in origins if o < ref_end)
    fractions = INJECTION_FRACTIONS[: args.limit] if args.limit else INJECTION_FRACTIONS

    print(
        f"测试段 {test_start}-{test_end}（{test_end - test_start} 小时），起点 {len(origins)}，"
        f"参考期截至 {ref_end}（{ref_origins_end} 个起点）",
        flush=True,
    )

    runs: list[dict] = []
    for kind, label in SCENARIOS:
        for frac in fractions:
            inject = test_start + int(frac * (test_end - test_start))
            y_d = monitoring.drift_series(ds.y, inject, kind)
            pred = forecasting.chronos_predict(y_d, ds.ts, origins, HORIZON)
            truth = np.stack([y_d[o + 1 : o + 1 + HORIZON] for o in origins])
            errors = np.abs(pred["point"] - truth).mean(axis=1)

            l2 = monitoring_v2.l2_run(errors, origins, inject, HORIZON, ref_origins_end)
            l1 = monitoring_v2.l1_run(y_d, test_start, test_end, inject, ref_end, window=24)

            for variant, res in l1.items():
                lead = (
                    None
                    if not (res["detected"] and l2["detected"])
                    else int(l2["latency_hours"] - res["latency_hours"])
                )
                runs.append(
                    {
                        "scenario": label,
                        "injection_frac": frac,
                        "injection_ts": str(ds.ts.iloc[inject]),
                        "variant": variant,
                        "l1_detected": res["detected"],
                        "l1_latency_hours": res["latency_hours"],
                        "l1_false_alarm_rate": res["false_alarm_rate"],
                        "l1_threshold": res["threshold"],
                        "l2_detected": l2["detected"],
                        "l2_latency_hours": l2["latency_hours"],
                        "l2_false_alarm_rate": l2["false_alarm_rate"],
                        "lead_hours": lead,
                    }
                )
            print(
                f"  {label} @ {ds.ts.iloc[inject]}：L2={l2['latency_hours']}h，"
                + "，".join(f"{v}={r['latency_hours']}h" for v, r in l1.items()),
                flush=True,
            )

    runs_df = pd.DataFrame(runs)
    runs_df.to_csv(OUT / "monitoring_v2_runs.csv", index=False)

    summary_rows = []
    for (label, variant), g in runs_df.groupby(["scenario", "variant"], sort=False):
        detected = g["l1_detected"].to_numpy()
        lat = pd.to_numeric(g["l1_latency_hours"], errors="coerce")
        l2_lat = pd.to_numeric(g["l2_latency_hours"], errors="coerce")
        l2_detected = g["l2_detected"].to_numpy()
        both = detected & l2_detected
        lead = pd.to_numeric(g.loc[both, "lead_hours"], errors="coerce")
        summary_rows.append(
            {
                "scenario": label,
                "variant": variant,
                "n_injections": len(g),
                "l1_detect_rate": round(float(detected.mean()), 4),
                "l1_median_latency_h": None if lat.dropna().empty else round(float(lat.median()), 1),
                "l1_p90_latency_h": None if lat.dropna().empty else round(float(lat.quantile(0.9)), 1),
                "l1_within_12h_rate": round(float((lat <= LEAD_TARGET_HOURS).mean()), 4),
                "l1_median_fpr": round(float(g["l1_false_alarm_rate"].median()), 4),
                "l2_detect_rate": round(float(l2_detected.mean()), 4),
                "l2_median_latency_h": None if l2_lat.dropna().empty else round(float(l2_lat.median()), 1),
                "median_lead_h_both_detected": None if lead.empty else round(float(lead.median()), 1),
            }
        )
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(OUT / "monitoring_v2_summary.csv", index=False)

    # H3' 判定只看主变体
    verdict_rows = []
    for label in [s[1] for s in SCENARIOS]:
        row = summary[(summary["scenario"] == label) & (summary["variant"] == PRIMARY)].iloc[0]
        cond_a = (
            row["l1_detect_rate"] >= 0.80
            and row["l1_within_12h_rate"] >= 0.80
            and row["l1_median_fpr"] <= 0.05
        )
        l2_median = row["l2_median_latency_h"]
        cond_b = (
            l2_median is None
            or pd.isna(l2_median)
            or float(l2_median) >= L2_SLOW_HOURS
            or float(row["l2_detect_rate"]) <= 0.50
        )
        verdict_rows.append(
            {
                "scenario": label,
                "variant": PRIMARY,
                "cond_a_l1_fast_and_calibrated": bool(cond_a),
                "cond_b_l2_slow_or_missing": bool(cond_b),
                "success": bool(cond_a and cond_b),
                "l1_within_12h_rate": row["l1_within_12h_rate"],
                "l1_median_latency_h": row["l1_median_latency_h"],
                "l2_median_latency_h": row["l2_median_latency_h"],
                "l2_detect_rate": row["l2_detect_rate"],
            }
        )

    successes = sum(1 for r in verdict_rows if r["success"])
    verdict = {
        "hypothesis": "H3'",
        "status": "supported" if successes >= 2 else "not_supported",
        "rule": "≥2/3 场景同时满足 (a) 主变体 window6 在 ≥80% 注入上 12 小时内检出且参考期 FPR≤5%；(b) L2 中位延迟≥24h 或未检出率≥50%",
        "evidence_scope": "frozen_test_segment_synthetic_drift",
        "evaluated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scenarios": verdict_rows,
        "relation_to_frozen_H3": "H3 的原判定不变（not_supported）；H3' 是事后提出的新假设，不得替代 H3",
        "design": {
            "injections_per_scenario": len(fractions),
            "injection_fractions": list(fractions),
            "reference_fraction": REF_FRACTION,
            "l1_primary_variant": PRIMARY,
            "l1_variants": list(monitoring_v2.VARIANTS),
            "mean_shift_sigma": 1.5,
            "variance_factor": 1.8,
        },
    }
    (OUT / "monitoring_v2_hypothesis.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\n===== 摘要（主变体 window6）=====")
    print(summary[summary["variant"] == PRIMARY].to_string(index=False))
    print("\n===== H3' =====")
    print(json.dumps(verdict["scenarios"], ensure_ascii=False, indent=2))
    print(f"\nH3': {verdict['status']}（{successes}/3 场景成立）")
    print("产物：monitoring_v2_runs.csv / monitoring_v2_summary.csv / monitoring_v2_hypothesis.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
