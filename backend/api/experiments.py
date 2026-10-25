"""实验结果查询：主表与配对差异（只读离线产物，不做任何推理）。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments" / "results"
COMBOS = ("household_h24", "household_h48", "metro_h24")

router = APIRouter(prefix="/api", tags=["experiments"])


def _records(df: pd.DataFrame) -> list[dict]:
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


@router.get("/model-comparison")
def model_comparison(combo: str = "household_h24"):
    """返回该组合在冻结测试段上的模型主表与配对差异。"""
    if combo not in COMBOS:
        raise HTTPException(400, f"未知组合 {combo}，可选：{list(COMBOS)}")

    main_path = OUT / "main_results.csv"
    diff_path = OUT / "paired_diff.csv"
    if not main_path.exists():
        return {"available": False, "reason": "尚未运行 scripts/run_w6.py"}

    main = pd.read_csv(main_path)
    main = main[main["combo"] == combo].copy()
    if main.empty:
        return {"available": False, "reason": f"主表中没有组合 {combo}"}

    diffs = pd.read_csv(diff_path) if diff_path.exists() else pd.DataFrame()
    if not diffs.empty:
        diffs = diffs[diffs["combo"] == combo]

    models = main[
        ["model", "mae", "rmse", "n_points", "coverage", "width_mean", "pinball_mean"]
    ].rename(columns={"width_mean": "width"})

    per_horizon: list[dict] = []
    ph_path = OUT / "per_horizon_test.csv"
    if ph_path.exists():
        ph = pd.read_csv(ph_path)
        ph = ph[ph["combo"] == combo]
        if not ph.empty:
            per_horizon = _records(
                ph[["model", "horizon", "mae", "rmse", "coverage", "width_mean", "pinball_mean"]]
            )

    dataset, _, horizon = combo.rpartition("_h")
    return {
        "available": True,
        "evidence_scope": "frozen_test_segment",
        "combo": combo,
        "available_combos": list(COMBOS),
        "dataset": dataset,
        "horizon": int(horizon),
        "models": _records(models),
        "paired_diff": _records(diffs) if not diffs.empty else [],
        "per_horizon": per_horizon,
    }
