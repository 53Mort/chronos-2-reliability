"""W0 冒烟测试：模型加载 -> 一次真实预测 -> 记录耗时/显存 -> 输出 CSV。

用法：
    .\.venv\Scripts\python.exe scripts\w0_smoke.py
    .\.venv\Scripts\python.exe scripts\w0_smoke.py --model amazon/chronos-bolt-tiny --context 512

输入：data/interim/household_hourly.parquet
输出：experiments/results/w0_smoke_predictions.csv
      experiments/results/w0_smoke_report.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "interim" / "household_hourly.parquet"
OUT_DIR = ROOT / "experiments" / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="amazon/chronos-2")
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument("--prediction-length", type=int, default=24)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(DATA).sort_values("timestamp").reset_index(drop=True)
    values = df["Global_active_power"].to_numpy(dtype="float64")
    need = args.context + args.prediction_length
    if len(df) < need:
        raise SystemExit(f"数据不足：{len(df)} 行 < context + H")

    # 从末尾向前找一段“无缺失、时间连续”的窗口，避免删行造成时间戳不等距
    split = None
    for end in range(len(values), need - 1, -1):
        if np.isfinite(values[end - need : end]).all():
            split = end - args.prediction_length
            break
    if split is None:
        raise SystemExit("找不到满足 context+H 的无缺失连续窗口")

    # 用最后 H 个点做留出，其余作为上下文
    context_df = pd.DataFrame(
        {
            "id": "household",
            "timestamp": df["timestamp"].iloc[split - args.context : split],
            "target": values[split - args.context : split],
        }
    )
    truth = pd.DataFrame(
        {
            "timestamp": df["timestamp"].iloc[split : split + args.prediction_length],
            "Global_active_power": values[split : split + args.prediction_length],
        }
    )

    from chronos import Chronos2Pipeline

    t0 = time.perf_counter()
    pipeline = Chronos2Pipeline.from_pretrained(args.model, device_map=args.device)
    load_s = time.perf_counter() - t0

    if args.device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    t0 = time.perf_counter()
    pred_df = pipeline.predict_df(
        context_df,
        prediction_length=args.prediction_length,
        quantile_levels=[0.05, 0.5, 0.95],
        id_column="id",
        timestamp_column="timestamp",
        target="target",
        batch_size=1,
    )
    if args.device == "cuda":
        torch.cuda.synchronize()
    infer_s = time.perf_counter() - t0

    peak_vram_mb = (
        torch.cuda.max_memory_allocated() / 1024**2 if args.device == "cuda" else None
    )

    pred_df = pred_df.reset_index(drop=True)
    out = pd.DataFrame(
        {
            "timestamp": pred_df["timestamp"],
            "y_true": truth["Global_active_power"].to_numpy(),
            "y_pred": pred_df["predictions"].to_numpy(),
            "q05": pred_df["0.05"].to_numpy(),
            "q95": pred_df["0.95"].to_numpy(),
        }
    )
    out["covered"] = (out["y_true"] >= out["q05"]) & (out["y_true"] <= out["q95"])
    csv_path = OUT_DIR / "w0_smoke_predictions.csv"
    out.to_csv(csv_path, index=False)

    report = {
        "model_id": args.model,
        "device": args.device,
        "context_length": args.context,
        "prediction_length": args.prediction_length,
        "load_seconds": round(load_s, 2),
        "inference_seconds": round(infer_s, 3),
        "peak_vram_mb": None if peak_vram_mb is None else round(peak_vram_mb, 1),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if args.device == "cuda" else None,
        "sanity": {
            "mae": round(float(np.mean(np.abs(out["y_true"] - out["y_pred"]))), 4),
            "coverage_h24": round(float(out["covered"].mean()), 4),
            "interval_width_mean": round(float((out["q95"] - out["q05"]).mean()), 4),
            "y_true_mean": round(float(out["y_true"].mean()), 4),
        },
        "output_csv": str(csv_path.relative_to(ROOT)),
    }
    report_path = OUT_DIR / "w0_smoke_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
