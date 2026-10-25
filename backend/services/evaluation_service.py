"""评估编排：把数据、模型、指标、校准、bootstrap 串成可复用服务。

设计要点：
- 默认只允许 val / cal 段；测试段必须显式传入 allow_test=True（W6 才用）。
- 预测记录先生成、后回填真实值，未到达的真实值不参与任何指标或校准。
- 所有指标与区间都基于同一批起点，保证模型之间可直接配对。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import bootstrap, calibration, data as data_mod, evaluation, forecasting

DEFAULT_MODELS = ("SeasonalNaive", "HistGradientBoosting", "Chronos2")


def _mae_fn(y_true, y_pred, mask):
    def f(idx: np.ndarray) -> float:
        m = mask[idx]
        return float(np.abs((y_pred[idx] - y_true[idx])[m]).mean())

    return f


def _coverage_fn(y_true, lower, upper, mask):
    def f(idx: np.ndarray) -> float:
        m = mask[idx]
        yt, lo, hi = y_true[idx][m], lower[idx][m], upper[idx][m]
        return float(((yt >= lo) & (yt <= hi)).mean())

    return f


def _width_fn(lower, upper, mask):
    def f(idx: np.ndarray) -> float:
        m = mask[idx]
        return float((upper[idx][m] - lower[idx][m]).mean())

    return f


def _records(origins, horizon, model, pred, ts, y, is_imputed, as_of, lower=None, upper=None, median=None):
    rec = data_mod.build_records(origins, horizon, model, ts)
    pos = {t: i for i, t in enumerate(ts.to_numpy())}
    idx = rec["target_ts"].map(pos).to_numpy().astype(int)
    rec["y_pred"] = np.asarray(pred).reshape(-1)
    if lower is not None:
        rec["q05"] = np.asarray(lower).reshape(-1)
        rec["q95"] = np.asarray(upper).reshape(-1)
        rec["q50"] = np.asarray(median).reshape(-1)
    rec = data_mod.backfill_actual(rec, y, ts, as_of)
    rec["is_imputed"] = is_imputed[idx]
    return rec


def run_segment(
    segment: str = "val",
    horizon: int = 24,
    models: tuple[str, ...] = DEFAULT_MODELS,
    max_origins: int | None = None,
    n_resamples: int = 1000,
    seed: int = 0,
    allow_test: bool = False,
    dataset: str = "household",
) -> dict:
    ds = data_mod.load(dataset)
    ds.assert_usable(segment, allow_test=allow_test)
    origins = data_mod.make_origins(
        ds, segment, horizon, stride=horizon, context=forecasting.FROZEN["context_length"],
        max_origins=max_origins, allow_test=allow_test,
    )
    if len(origins) < 8:
        raise RuntimeError(f"{segment} 段可用起点仅 {len(origins)} 个，无法评估")

    y = ds.y
    ts = ds.ts
    truth = np.stack([y[o + 1 : o + 1 + horizon] for o in origins])
    mask = np.stack([~ds.is_imputed[o + 1 : o + 1 + horizon] for o in origins])
    as_of = pd.Timestamp(ts.iloc[origins[-1] + horizon])

    preds: dict[str, dict] = {}
    if "Chronos2" in models:
        preds["Chronos2"] = forecasting.chronos_predict(y, ts, origins, horizon)
    if "SeasonalNaive" in models:
        preds["SeasonalNaive"] = {"point": forecasting.seasonal_naive_predict(y, origins, horizon)}
    if "HistGradientBoosting" in models:
        preds["HistGradientBoosting"] = {
            "point": forecasting.hgb_predict(y, ts, origins, horizon, is_imputed=ds.is_imputed)
        }

    summary_rows, per_h_rows, records = [], [], []
    for name, p in preds.items():
        lower = p.get("q05")
        upper = p.get("q95")
        median = p.get("q50")
        m = evaluation.score_arrays(truth, p["point"], mask, lower, upper, median)
        summary_rows.append({"model": name, "segment": segment, **m})
        ph = evaluation.per_horizon_frame(truth, p["point"], mask, lower, upper, median)
        ph.insert(0, "model", name)
        per_h_rows.append(ph)
        records.append(
            _records(origins, horizon, name, p["point"], ts, y, ds.is_imputed, as_of, lower, upper, median)
        )

    summary = pd.DataFrame(summary_rows)
    per_horizon = pd.concat(per_h_rows, ignore_index=True)
    records_df = pd.concat(records, ignore_index=True)

    ci_rows = []
    if "Chronos2" in preds:
        p = preds["Chronos2"]
        for block_len in (1, 2, 4):
            for metric, fn in (
                ("mae", _mae_fn(truth, p["point"], mask)),
                ("coverage", _coverage_fn(truth, p["q05"], p["q95"], mask)),
                ("width", _width_fn(p["q05"], p["q95"], mask)),
            ):
                res = bootstrap.bootstrap_ci(
                    fn, len(origins), n_resamples=n_resamples, block_len=block_len, seed=seed
                )
                ci_rows.append(
                    {
                        "model": "Chronos2",
                        "metric": metric,
                        "point": round(res["point"], 4),
                        "lo": round(res["lo"], 4),
                        "hi": round(res["hi"], 4),
                        "block_len_origins": block_len,
                        "block_len_hours": block_len * horizon,
                        "n_resamples": n_resamples,
                    }
                )

    paired_rows = []
    if "Chronos2" in preds:
        for other in ("SeasonalNaive", "HistGradientBoosting"):
            if other not in preds:
                continue
            for metric, fn_a, fn_b in (
                (
                    "mae",
                    _mae_fn(truth, preds["Chronos2"]["point"], mask),
                    _mae_fn(truth, preds[other]["point"], mask),
                ),
            ):
                res = bootstrap.paired_bootstrap_ci(
                    fn_a, fn_b, len(origins), n_resamples=n_resamples, block_len=1, seed=seed
                )
                paired_rows.append(
                    {
                        "contrast": f"Chronos2 - {other}",
                        "metric": metric,
                        "point": round(res["point"], 4),
                        "lo": round(res["lo"], 4),
                        "hi": round(res["hi"], 4),
                        "n_resamples": n_resamples,
                    }
                )

    return {
        "segment": segment,
        "horizon": horizon,
        "n_origins": len(origins),
        "origins": origins,
        "summary": summary,
        "per_horizon": per_horizon,
        "records": records_df,
        "bootstrap_ci": pd.DataFrame(ci_rows),
        "paired_diff": pd.DataFrame(paired_rows),
        "truth": truth,
        "mask": mask,
        "preds": preds,
        "origins_ts": [str(ts.iloc[o]) for o in origins],
    }


def fit_calibration(horizon: int = 24, max_origins: int | None = None, dataset: str = "household") -> dict:
    """在校准段估计逐 horizon 的 q，不使用任何测试数据。"""
    ds = data_mod.load(dataset)
    origins = data_mod.make_origins(
        ds, "cal", horizon, stride=horizon, context=forecasting.FROZEN["context_length"],
        max_origins=max_origins,
    )
    pred = forecasting.chronos_predict(ds.y, ds.ts, origins, horizon)
    truth = np.stack([ds.y[o + 1 : o + 1 + horizon] for o in origins])
    mask = np.stack([~ds.is_imputed[o + 1 : o + 1 + horizon] for o in origins])

    scores = calibration.conformal_scores(pred["q05"], pred["q95"], truth)
    scores = np.where(mask, scores, np.nan)
    fitted = calibration.fit_thresholds(scores, alpha=0.10, min_samples=100)

    table = pd.DataFrame(
        {
            "horizon": np.arange(1, horizon + 1),
            "n_cal": fitted["n_cal"],
            "k": fitted["k"],
            "q": np.round(fitted["q"], 4),
            "sufficient": fitted["sufficient"],
            "enough_for_stable": fitted["enough_for_stable"],
        }
    )
    return {
        "horizon": horizon,
        "n_origins": len(origins),
        "origins": origins,
        "fitted": fitted,
        "table": table,
        "pred": pred,
        "truth": truth,
        "mask": mask,
        "scores": scores,
    }


def calibration_dry_run(horizon: int = 24, fit_fraction: float = 0.6) -> dict:
    """校准流程自检：把校准段按时间切成前 60%（拟合 q）/后 40%（评估）。

    这**不是**论文结果，只用于验证代码通路；正式结论必须在测试段（W6）给出。
    """
    fit = fit_calibration(horizon=horizon)
    n = fit["n_origins"]
    cut = int(n * fit_fraction)

    pred, truth, mask, scores = fit["pred"], fit["truth"], fit["mask"], fit["scores"]
    fitted = calibration.fit_thresholds(scores[:cut], alpha=0.10, min_samples=100)
    lo, hi = calibration.expand(pred["q05"][cut:], pred["q95"][cut:], fitted["q"])

    raw = evaluation.score_arrays(
        truth[cut:], pred["point"][cut:], mask[cut:], pred["q05"][cut:], pred["q95"][cut:], pred["q50"][cut:]
    )
    cal = evaluation.score_arrays(truth[cut:], pred["point"][cut:], mask[cut:], lo, hi, pred["q50"][cut:])
    return {
        "fit_origins": cut,
        "eval_origins": n - cut,
        "raw": raw,
        "calibrated": cal,
        "fitted": fitted,
        "note": "dry-run：校准段内部时间切分，仅验证代码通路，不作为论文结果",
    }
