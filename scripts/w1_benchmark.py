"""W1 基准测试：批量吞吐 / context 敏感性 / 冷热启动。

设计约束（避免污染最终测试段）：
- 预测起点只从“验证段”中取，验证段位于数据中部，与末尾的测试段在时间上完全隔离。
- 所有窗口要求无缺失值，不做任何插值，避免把预处理决策带进选型。
- 本脚本的输出只用于选择模型与 context_length，不作为论文的确认性结果。

用法：
    .\.venv\Scripts\python.exe scripts\w1_benchmark.py
    .\.venv\Scripts\python.exe scripts\w1_benchmark.py --origins 96 --horizon 24
"""

from __future__ import annotations

import argparse
import gc
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "interim" / "household_hourly.parquet"
OUT_DIR = ROOT / "experiments" / "results"

# 预注册计划中的切分比例（W3 会用同一套比例并冻结具体时间戳）
SPLITS = {"train": 0.50, "val": 0.15, "cal": 0.15, "test": 0.20}
TARGET = "Global_active_power"


def build_origins(values: np.ndarray, n_origins: int, horizon: int, context: int) -> list[int]:
    """在验证段内按 stride=horizon 取预测起点，要求 context+H 窗口全无缺失。

    上下文允许回溯到训练段（只用历史数据，不构成泄漏）；预测目标与真值都落在验证段内。
    """
    n = len(values)
    train_end = int(n * SPLITS["train"])
    val_end = int(n * (SPLITS["train"] + SPLITS["val"]))
    origins: list[int] = []
    # origins[i] 是“上下文最后一个点的下标”，未来真值从 origins[i]+1 开始
    o = train_end
    while o + horizon < val_end and len(origins) < n_origins:
        if o - context + 1 >= 0:
            window = values[o - context + 1 : o + horizon + 1]
            if np.isfinite(window).all():
                origins.append(o)
        o += horizon
    return origins


def make_batch_df(values: np.ndarray, ts: pd.Series, origins: list[int], context: int) -> pd.DataFrame:
    frames = []
    for i, o in enumerate(origins):
        start = o - context + 1
        frames.append(
            pd.DataFrame(
                {
                    "id": f"o{i:03d}",
                    "timestamp": ts.iloc[start : o + 1].to_numpy(),
                    "target": values[start : o + 1],
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def make_truth_df(values: np.ndarray, ts: pd.Series, origins: list[int], horizon: int) -> pd.DataFrame:
    frames = []
    for i, o in enumerate(origins):
        frames.append(
            pd.DataFrame(
                {
                    "id": f"o{i:03d}",
                    "timestamp": ts.iloc[o + 1 : o + 1 + horizon].to_numpy(),
                    "y_true": values[o + 1 : o + 1 + horizon],
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def evaluate(pred_df: pd.DataFrame, truth: pd.DataFrame) -> dict:
    merged = truth.merge(
        pred_df[["id", "timestamp", "predictions", "0.05", "0.5", "0.95"]], on=["id", "timestamp"]
    )
    err = merged["y_true"] - merged["predictions"]
    covered = (merged["y_true"] >= merged["0.05"]) & (merged["y_true"] <= merged["0.95"])

    # Pinball loss（分位数损失）：rho_q(y - y_hat) = max(q*(y-y_hat), (q-1)*(y-y_hat))
    pinball = {}
    for q in ("0.05", "0.5", "0.95"):
        diff = merged["y_true"] - merged[q]
        pinball[q] = np.maximum(float(q) * diff, (float(q) - 1) * diff).mean()

    return {
        "mae": round(float(err.abs().mean()), 4),
        "rmse": round(float(np.sqrt((err**2).mean())), 4),
        "coverage90": round(float(covered.mean()), 4),
        "width_mean": round(float((merged["0.95"] - merged["0.05"]).mean()), 4),
        "pinball_mean": round(float(np.mean(list(pinball.values()))), 4),
        "n_points": int(len(merged)),
    }


def run_config(pipeline, values, ts, origins, context, horizon, batch, cross_learning, supports_ctx=True) -> dict:
    batch_df = make_batch_df(values, ts, origins, context)
    truth = make_truth_df(values, ts, origins, horizon)

    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

    extra = {}
    if supports_ctx:
        extra["context_length"] = context
        extra["cross_learning"] = cross_learning

    t0 = time.perf_counter()
    pred_df = pipeline.predict_df(
        batch_df,
        prediction_length=horizon,
        quantile_levels=[0.05, 0.5, 0.95],
        id_column="id",
        timestamp_column="timestamp",
        target="target",
        batch_size=batch,
        **extra,
    )
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0

    peak = torch.cuda.max_memory_allocated() / 1024**2 if torch.cuda.is_available() else None
    metrics = evaluate(pred_df.reset_index(drop=True), truth)
    return {
        "status": "ok",
        "total_s": round(elapsed, 2),
        "s_per_origin": round(elapsed / len(origins), 4),
        "peak_vram_mb": None if peak is None else round(peak, 1),
        **metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--origins", type=int, default=96)
    parser.add_argument("--horizon", type=int, default=24)
    parser.add_argument("--contexts", default="512,1024,2048")
    parser.add_argument("--models", default="amazon/chronos-2,amazon/chronos-bolt-tiny")
    parser.add_argument("--out", default="w1_benchmark.csv")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(DATA).sort_values("timestamp").reset_index(drop=True)
    values = df[TARGET].to_numpy(dtype="float64")
    ts = df["timestamp"]
    print(f"数据: {len(df)} 行, {ts.min()} ~ {ts.max()}, 缺失 {int(np.isnan(values).sum())} 行")

    from chronos import BaseChronosPipeline

    rows: list[dict] = []
    cold_load: dict[str, float] = {}

    # 所有配置共用同一组预测起点，保证只有 context/模型不同，其余条件一致
    max_context = max(int(c) for c in args.contexts.split(","))
    origins = build_origins(values, args.origins, args.horizon, max_context)
    print(f"共用预测起点 {len(origins)} 个（验证段内，最长 context 窗口无缺失）", flush=True)
    if len(origins) < 8:
        raise SystemExit("可用起点不足，请减小 context 或增加数据")

    grid = [
        (model_id.strip(), int(ctx))
        for model_id in args.models.split(",")
        for ctx in args.contexts.split(",")
    ]
    batches = [16, 32, 64]
    if args.origins <= 32:
        batches = [32]

    for model_id, context in grid:
        print(f"\n=== {model_id}  context={context} ===", flush=True)
        t0 = time.perf_counter()
        pipeline = BaseChronosPipeline.from_pretrained(model_id, device_map="cuda")
        is_chronos2 = "chronos-2" in model_id
        load_s = time.perf_counter() - t0
        cold_load[model_id] = round(load_s, 2)
        print(f"加载耗时 {load_s:.2f}s", flush=True)

        for batch in batches:
            tag = f"{model_id} ctx={context} bs={batch}"
            try:
                res = run_config(
                    pipeline, values, ts, origins, context, args.horizon, batch, False, is_chronos2
                )
                print(
                    f"  {tag}: {res['total_s']}s ({res['s_per_origin']}s/起点)  "
                    f"VRAM={res['peak_vram_mb']}MB  MAE={res['mae']}  "
                    f"cov={res['coverage90']}  width={res['width_mean']}  "
                    f"pinball={res['pinball_mean']}",
                    flush=True,
                )
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                res = {"status": "oom"}
                print(f"  {tag}: 显存不足(OOM)", flush=True)

            rows.append(
                {
                    "model": model_id,
                    "context": context,
                    "batch_size": batch,
                    "cross_learning": False,
                    "n_origins": len(origins),
                    "horizon": args.horizon,
                    **res,
                }
            )

        # 交叉学习对照：只在 chronos-2 / ctx=1024 上跑一次，检验是否值得采纳
        if model_id == "amazon/chronos-2" and context == 1024:
            try:
                res = run_config(
                    pipeline, values, ts, origins, context, args.horizon, 100, True, is_chronos2
                )
                print(
                    f"  cross_learning=True bs=100: {res['total_s']}s  MAE={res['mae']}  "
                    f"cov={res['coverage90']}  width={res['width_mean']}",
                    flush=True,
                )
                rows.append(
                    {
                        "model": model_id,
                        "context": context,
                        "batch_size": 100,
                        "cross_learning": True,
                        "n_origins": len(origins),
                        "horizon": args.horizon,
                        **res,
                    }
                )
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                print("  cross_learning=True: OOM", flush=True)

        del pipeline
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    result = pd.DataFrame(rows)
    csv_path = OUT_DIR / args.out
    result.to_csv(csv_path, index=False)

    meta = {
        "data": str(DATA.relative_to(ROOT)),
        "origins_per_config": args.origins,
        "horizon": args.horizon,
        "split_ratios": SPLITS,
        "origin_policy": "验证段内 stride=horizon，窗口(context+H)无缺失，未做插值",
        "cold_load_seconds_per_model": cold_load,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch": torch.__version__,
    }
    (OUT_DIR / (Path(args.out).stem + "_meta.json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ok = result[result["status"] == "ok"].copy()
    if not ok.empty:
        print("\n=== 按 pinball_mean 排序（前 10）===")
        cols = [
            "model",
            "context",
            "batch_size",
            "pinball_mean",
            "mae",
            "coverage90",
            "width_mean",
            "total_s",
            "peak_vram_mb",
        ]
        print(ok.sort_values("pinball_mean")[cols].head(10).to_string(index=False))
    print(f"\n结果已写入 {csv_path}")


if __name__ == "__main__":
    main()
