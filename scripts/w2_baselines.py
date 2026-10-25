"""W2 产物：验证段基线对比表。

模型实现已统一到 backend/services/forecasting.py，本脚本只负责取数、评估与落盘，
避免与 W3 评估服务出现两份实现。

用法：
    .\.venv\Scripts\python.exe scripts\w2_baselines.py
输出：
    experiments/results/baseline_comparison.csv
    experiments/results/baseline_per_horizon.csv
    experiments/results/w2_baseline_meta.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services import data as data_mod  # noqa: E402
from backend.services import evaluation, forecasting  # noqa: E402

OUT = ROOT / "experiments" / "results"
HORIZON = 24


def main() -> None:
    ds = data_mod.load()
    origins = data_mod.make_origins(
        ds, "val", HORIZON, stride=HORIZON, context=forecasting.FROZEN["context_length"]
    )
    truth = np.stack([ds.y[o + 1 : o + 1 + HORIZON] for o in origins])
    mask = np.stack([~ds.is_imputed[o + 1 : o + 1 + HORIZON] for o in origins])
    print(f"验证段起点 {len(origins)} 个，评分点 {int(mask.sum())}", flush=True)

    preds = {
        "SeasonalNaive": {"point": forecasting.seasonal_naive_predict(ds.y, origins, HORIZON)},
        "HistGradientBoosting": {"point": forecasting.hgb_predict(ds.y, ds.ts, origins, HORIZON)},
        "Chronos2": forecasting.chronos_predict(ds.y, ds.ts, origins, HORIZON),
    }

    rows, per_h = [], []
    for name, p in preds.items():
        lo, hi, med = p.get("q05"), p.get("q95"), p.get("q50")
        rows.append(
            {
                "model": name,
                "n_origins": len(origins),
                **evaluation.score_arrays(truth, p["point"], mask, lo, hi, med),
            }
        )
        frame = evaluation.per_horizon_frame(truth, p["point"], mask, lo, hi, med)
        frame.insert(0, "model", name)
        per_h.append(frame)

    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "baseline_comparison.csv", index=False)
    pd.concat(per_h, ignore_index=True).to_csv(OUT / "baseline_per_horizon.csv", index=False)

    meta = {
        "split_file": "experiments/configs/splits.json",
        "origins": len(origins),
        "horizon": HORIZON,
        "origin_policy": "验证段内 stride=H，未来 H 步均为真实观测（非插值）",
        "chronos": forecasting.FROZEN,
        "hgb": {
            "features": "lag_1..lag_24, lag_168, hour(t+h), dow(t+h), is_weekend(t+h)",
            "training": "每 24 个起点重训一次；训练窗口最多前 8760 小时；direct multi-step",
            "params": {"max_iter": 150, "learning_rate": 0.1, "max_leaf_nodes": 31, "random_state": 0},
        },
        "seasonal_naive": "重复上一日同时刻的 24 个观测值",
        "scoring": "is_imputed=True 的点不参与指标计算",
    }
    (OUT / "w2_baseline_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
