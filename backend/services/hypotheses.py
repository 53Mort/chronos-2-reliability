"""H1/H2/H3 预注册判定规则。

阈值来自 experiments/configs/primary.yaml，任何一项都不得在看到测试结果后修改。
判定结果只有三种：supported / not_supported / undetermined。
"""

from __future__ import annotations

H1_COVERAGE_THRESHOLD = 0.85
H2_MIN_GAP_REDUCTION = 0.50
H2_MAX_WIDTH_INCREASE = 0.25
H2_MIN_ASSESSABLE = 2
H3_MIN_ADVANCE_FRACTION = 0.5  # H/2
H3_MIN_SCENARIOS = 2


def evaluate_h1(coverage_raw: float) -> dict:
    ok = coverage_raw < H1_COVERAGE_THRESHOLD
    return {
        "hypothesis": "H1",
        "status": "supported" if ok else "not_supported",
        "observed": {"coverage_raw": round(float(coverage_raw), 4)},
        "rule": f"主配置测试集原始 90% 区间覆盖率 < {H1_COVERAGE_THRESHOLD}",
    }


def evaluate_h2(combos: list[dict]) -> dict:
    """combos: [{name, coverage_raw, coverage_cal, width_raw, width_cal}, ...]"""
    rows = []
    for c in combos:
        assessable = c["coverage_raw"] < H1_COVERAGE_THRESHOLD
        row = {"name": c["name"], "assessable": assessable}
        if assessable and c.get("coverage_cal") is not None:
            gap_raw = abs(c["coverage_raw"] - 0.90)
            gap_cal = abs(c["coverage_cal"] - 0.90)
            gap_reduction = (gap_raw - gap_cal) / gap_raw if gap_raw > 0 else 0.0
            width_increase = (c["width_cal"] - c["width_raw"]) / c["width_raw"]
            row.update(
                {
                    "gap_reduction": round(float(gap_reduction), 4),
                    "width_increase": round(float(width_increase), 4),
                    "success": bool(
                        gap_reduction >= H2_MIN_GAP_REDUCTION
                        and width_increase <= H2_MAX_WIDTH_INCREASE
                    ),
                }
            )
        rows.append(row)

    assessable = [r for r in rows if r["assessable"] and "success" in r]
    if len(assessable) < H2_MIN_ASSESSABLE:
        status = "undetermined"
        reason = f"可评估组合仅 {len(assessable)} 个，少于 {H2_MIN_ASSESSABLE}，按预注册规则不作总体判定"
    else:
        successes = sum(1 for r in assessable if r["success"])
        need = 2 if len(assessable) >= 3 else len(assessable)
        status = "supported" if successes >= need else "not_supported"
        reason = f"{successes}/{len(assessable)} 个可评估组合满足单组合条件（需 {need} 个）"

    return {
        "hypothesis": "H2",
        "status": status,
        "reason": reason,
        "combos": rows,
    }


def _finite(v) -> bool:
    """过滤 None 与 NaN：pandas 读回缺失值时给的是 NaN，不是 None。"""
    return v is not None and v == v


def evaluate_h3(scenarios: list[dict], horizon: int) -> dict:
    """scenarios: [{name, l1_latency_steps: [...], l2_latency_steps: [...]}, ...]

    每个场景先取重复实验的中位数；未检测（None / NaN）按“未检测”处理，不当作 0 延迟。
    """
    need = H3_MIN_ADVANCE_FRACTION * horizon
    rows = []
    for s in scenarios:
        l1 = [v for v in s.get("l1_latency_steps", []) if _finite(v)]
        l2 = [v for v in s.get("l2_latency_steps", []) if _finite(v)]
        n_rep = len(s.get("l1_latency_steps", []))
        l1_med = float(np_median(l1)) if l1 else None
        l2_med = float(np_median(l2)) if l2 else None
        advance = None if (l1_med is None or l2_med is None) else l2_med - l1_med
        rows.append(
            {
                "scenario": s["name"],
                "repeats": n_rep,
                "l1_detected": len(l1),
                "l2_detected": len(l2),
                "l1_median_steps": l1_med,
                "l2_median_steps": l2_med,
                "advance_steps": advance,
                "success": bool(advance is not None and advance >= need),
            }
        )

    successes = sum(1 for r in rows if r["success"])
    status = "supported" if successes >= H3_MIN_SCENARIOS else "not_supported"
    return {
        "hypothesis": "H3",
        "status": status,
        "reason": f"{successes}/{len(rows)} 个场景满足 L1 比 L2 提前 ≥ {need:g} 步（需 {H3_MIN_SCENARIOS} 个）",
        "scenarios": rows,
    }


def np_median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2
