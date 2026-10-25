import pytest
from fastapi import HTTPException

from backend.api import experiments, monitoring


def test_calibration_summary_switches_combo():
    primary = monitoring.calibration_summary()
    metro = monitoring.calibration_summary("metro_h24")

    assert primary["available"] and metro["available"]
    assert primary["combo"] == "household_h24"
    assert metro["combo"] == "metro_h24"
    assert metro["dataset"] == "metro"
    assert len(metro["per_horizon"]) == 24
    assert metro["available_combos"] == list(monitoring.COMBOS)


def test_calibration_summary_rejects_unknown_combo():
    with pytest.raises(HTTPException) as exc:
        monitoring.calibration_summary("nope")
    assert exc.value.status_code == 400


def test_model_comparison_returns_models_and_diffs():
    res = experiments.model_comparison("household_h24")
    assert res["available"]
    assert res["dataset"] == "household"
    assert res["horizon"] == 24
    assert {m["model"] for m in res["models"]} == {
        "Chronos2",
        "SeasonalNaive",
        "HistGradientBoosting",
    }
    assert len(res["paired_diff"]) == 2
    assert all(d["hi"] < 0 for d in res["paired_diff"])


def test_model_comparison_rejects_unknown_combo():
    with pytest.raises(HTTPException) as exc:
        experiments.model_comparison("nope")
    assert exc.value.status_code == 400
