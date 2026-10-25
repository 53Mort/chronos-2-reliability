"""校准结果与 L1/L2 监测事件接口。

数据来源：
- 监测事件：SQLite monitoring_events（由 scripts/run_w5.py 写入）
- 校准对比：experiments/results/coverage_results.csv 与 calibration_tables_test.csv
  （W6 冻结测试段正式结果，主配置 household_h24）
- 假设判定：experiments/results/hypotheses_final.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
from fastapi import APIRouter

from .. import db

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments" / "results"

# W6 主配置：冻结测试段上的正式覆盖结论
PRIMARY_COMBO = "household_h24"
COVERAGE_PATH = OUT / "coverage_results.csv"
CAL_TABLE_PATH = OUT / "calibration_tables_test.csv"
META_PATH = OUT / "w6_meta.json"
HYPOTHESES_PATH = OUT / "hypotheses_final.json"

router = APIRouter(prefix="/api", tags=["monitoring"])


def _records(df: pd.DataFrame) -> list[dict]:
    """把 NaN 转成 None，避免 JSON 序列化失败。"""
    return df.astype(object).where(pd.notna(df), None).to_dict(orient="records")


def _clean(obj):
    """递归把 NaN/Inf 替换为 None。"""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


@router.get("/monitoring/events")
def monitoring_events(limit: int = 200):
    return {"items": db.list_monitoring_events(limit)}


@router.get("/calibration")
def calibration_summary():
    if not COVERAGE_PATH.exists() or not CAL_TABLE_PATH.exists():
        return {"available": False, "reason": "尚未运行 scripts/run_w6.py（冻结测试段正式结果）"}

    coverage = pd.read_csv(COVERAGE_PATH)
    coverage = coverage[coverage["combo"] == PRIMARY_COMBO].reset_index(drop=True)
    table = pd.read_csv(CAL_TABLE_PATH)
    table = table[table["combo"] == PRIMARY_COMBO].reset_index(drop=True)
    if coverage.empty or table.empty:
        return {"available": False, "reason": f"结果文件中没有主配置 {PRIMARY_COMBO}"}

    meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {}
    hit = next((r for r in meta.get("results", []) if r.get("combo") == PRIMARY_COMBO), {})
    n_points = hit.get("n_points")

    summary = coverage.assign(n_points=n_points)[
        [
            "stage",
            "coverage",
            "coverage_lo",
            "coverage_hi",
            "width",
            "width_lo",
            "width_hi",
            "coverage_gap",
            "pinball",
            "gap_reduction",
            "width_increase",
            "n_points",
        ]
    ]

    hypotheses = None
    if HYPOTHESES_PATH.exists():
        verdict = json.loads(HYPOTHESES_PATH.read_text(encoding="utf-8"))
        hypotheses = {key: verdict.get(key) for key in ("H1", "H2", "H3")}

    return {
        "available": True,
        "evidence_scope": "frozen_test_segment",
        "combo": PRIMARY_COMBO,
        "dataset": str(coverage["dataset"].iloc[0]),
        "horizon": int(coverage["horizon"].iloc[0]),
        "n_origins": hit.get("n_origins"),
        "n_points": n_points,
        "unlocked_at": meta.get("unlocked_at"),
        "summary": _records(summary),
        "per_horizon": _records(table),
        "insufficient_horizons": int((~table["enough_for_stable"].astype(bool)).sum()),
        "n_cal_median": int(table["n_cal"].median()),
        "hypotheses": _clean(hypotheses),
    }


@router.get("/monitoring/drift")
def drift_summary():
    summary_path = OUT / "w5_drift_summary.csv"
    runs_path = OUT / "w5_drift_runs.csv"
    hypothesis_path = OUT / "w5_hypotheses_preview.json"
    if not summary_path.exists():
        return {"available": False, "reason": "尚未运行 scripts/run_w5.py"}

    return {
        "available": True,
        "evidence_scope": "validation_dry_run",
        "summary": _records(pd.read_csv(summary_path)),
        "runs": _records(pd.read_csv(runs_path)) if runs_path.exists() else [],
        "hypotheses": _clean(json.loads(hypothesis_path.read_text(encoding="utf-8")))
        if hypothesis_path.exists()
        else None,
    }
