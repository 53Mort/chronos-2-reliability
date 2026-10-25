"""校验时间切分与 purge 隔离，避免测试标签被任何上游步骤使用。"""

import pandas as pd
import pytest

from backend.services import data as data_mod


@pytest.fixture(scope="module")
def ds():
    return data_mod.load()


def test_segments_are_contiguous_and_complete(ds):
    order = ["train", "val", "cal", "test"]
    expected_start = 0
    for name in order:
        info = ds.splits["segments"][name]
        assert info["row_start"] == expected_start, f"{name} 起点不连续"
        assert info["row_end_exclusive"] > info["row_start"]
        expected_start = info["row_end_exclusive"]
    assert expected_start == ds.splits["n_rows"]


def test_ratios_match_declared(ds):
    ratios = ds.splits["ratios"]
    n = ds.splits["n_rows"]
    for name, r in ratios.items():
        seg = ds.splits["segments"][name]
        actual = seg["n_rows"] / n
        assert abs(actual - r) < 0.005, f"{name} 实际比例 {actual:.4f} 偏离声明值 {r}"


def test_timestamps_are_hourly_and_ordered(ds):
    diffs = ds.ts.diff().dropna().unique()
    assert len(diffs) == 1
    assert pd.Timedelta(hours=1) == diffs[0]


def test_purge_guard_passes(ds):
    for h in (24, 48):
        report = data_mod.assert_no_leakage(ds, h)
        assert report["pass"] is True
        assert pd.Timestamp(report["last_cal_target_ts"]) < pd.Timestamp(report["test_start_ts"])


def test_test_segment_is_locked(ds):
    with pytest.raises(PermissionError):
        data_mod.make_origins(ds, "test", horizon=24, context=2048)
