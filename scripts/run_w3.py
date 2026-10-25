"""W3：滚动评估、静态校准与 block bootstrap 的一次性运行入口。

默认只跑验证段与校准段，**不读取测试段**。
    .\.venv\Scripts\python.exe scripts\run_w3.py
    .\.venv\Scripts\python.exe scripts\run_w3.py --max-origins 48 --n-resamples 200   # 快速自检
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services import data as data_mod  # noqa: E402
from backend.services import evaluation_service as svc  # noqa: E402
from backend.services import forecasting  # noqa: E402

OUT = ROOT / "experiments" / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--horizon", type=int, default=24)
    parser.add_argument("--max-origins", type=int, default=None)
    parser.add_argument("--n-resamples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    ds = data_mod.load()

    purge = data_mod.assert_no_leakage(ds, args.horizon)
    (OUT / "w3_purge_report.json").write_text(
        json.dumps(purge, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"purge 校验通过：最后校准目标 {purge['last_cal_target_ts']} < 测试起点 {purge['test_start_ts']}")

    print("=== 验证段滚动评估 ===", flush=True)
    val = svc.run_segment(
        segment="val",
        horizon=args.horizon,
        max_origins=args.max_origins,
        n_resamples=args.n_resamples,
        seed=args.seed,
    )
    print(f"起点数 {val['n_origins']}")
    val["summary"].to_csv(OUT / "w3_metrics_summary.csv", index=False)
    val["per_horizon"].to_csv(OUT / "w3_metrics_by_horizon.csv", index=False)
    val["bootstrap_ci"].to_csv(OUT / "w3_bootstrap_ci.csv", index=False)
    val["paired_diff"].to_csv(OUT / "w3_paired_diff.csv", index=False)
    val["records"].to_parquet(OUT / "w3_predictions_val.parquet", index=False)
    print(val["summary"].to_string(index=False))
    print("\nChronos-2 95% block bootstrap：")
    print(val["bootstrap_ci"].to_string(index=False))
    if not val["paired_diff"].empty:
        print("\n配对差异（正数表示 Chronos-2 误差更大）：")
        print(val["paired_diff"].to_string(index=False))

    print("\n=== 校准段阈值估计 ===", flush=True)
    fitted = svc.fit_calibration(horizon=args.horizon, max_origins=args.max_origins)
    fitted["table"].to_csv(OUT / "w3_calibration_table.csv", index=False)
    t = fitted["table"]
    print(
        f"校准起点 {fitted['n_origins']} 个；"
        f"每 horizon n_cal 中位数 {int(t['n_cal'].median())}；"
        f"样本不足 horizon 数 {int((~t['sufficient']).sum())}；"
        f"低于 100 的 horizon 数 {int((~t['enough_for_stable']).sum())}"
    )
    print(t.head(5).to_string(index=False))

    print("\n=== 校准流程自检（dry-run，非论文结果）===", flush=True)
    dry = svc.calibration_dry_run(horizon=args.horizon)
    pd.DataFrame(
        [
            {"stage": "raw", **dry["raw"]},
            {"stage": "calibrated", **dry["calibrated"]},
        ]
    ).to_csv(OUT / "w3_calibration_dryrun.csv", index=False)
    print(f"拟合起点 {dry['fit_origins']} / 评估起点 {dry['eval_origins']}")
    print(f"  原始区间：覆盖 {dry['raw']['coverage']}  宽度 {dry['raw']['width_mean']}")
    print(f"  校准区间：覆盖 {dry['calibrated']['coverage']}  宽度 {dry['calibrated']['width_mean']}")

    meta = {
        "stage": "W3",
        "horizon": args.horizon,
        "segment": "val",
        "n_origins": val["n_origins"],
        "origin_stride": args.horizon,
        "bootstrap": {
            "method": "moving-block, resample origins",
            "resamples": args.n_resamples,
            "seed": args.seed,
            "block_len_sensitivity_origins": [1, 2, 4],
        },
        "chronos": forecasting.FROZEN,
        "test_segment_used": False,
        "calibration": {
            "alpha": 0.10,
            "min_samples": 100,
            "per_horizon": True,
        },
        "outputs": [
            "w3_predictions_val.parquet",
            "w3_metrics_summary.csv",
            "w3_metrics_by_horizon.csv",
            "w3_bootstrap_ci.csv",
            "w3_paired_diff.csv",
            "w3_calibration_table.csv",
            "w3_calibration_dryrun.csv",
            "w3_purge_report.json",
        ],
    }
    (OUT / "w3_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nW3 产物已写入 experiments/results/")


if __name__ == "__main__":
    main()
