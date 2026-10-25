"""校验真实值回填的生命周期：未到达的真实值不得进入误差或校准。"""

import numpy as np
import pandas as pd
import pytest

from backend.services import data as data_mod


@pytest.fixture(scope="module")
def ds():
    return data_mod.load()


def test_backfill_respects_as_of(ds):
    origins = data_mod.make_origins(ds, "val", horizon=24, context=2048, max_origins=3)
    rec = data_mod.build_records(origins, 24, "unit-test", ds.ts)
    o = origins[0]

    early = data_mod.backfill_actual(rec, ds.y, ds.ts, as_of=pd.Timestamp(ds.ts.iloc[o + 12]))
    filled = early[early["origin_ts"] == ds.ts.iloc[o]]
    assert filled["actual_value"].notna().sum() == 12
    assert (filled["status"] == "pending").sum() == 12
    # 未到达的点必须为空，不能被未来标签填充
    assert filled.loc[filled["status"] == "pending", "actual_value"].isna().all()

    late = data_mod.backfill_actual(rec, ds.y, ds.ts, as_of=pd.Timestamp(ds.ts.iloc[o + 24]))
    filled_late = late[late["origin_ts"] == ds.ts.iloc[o]]
    assert filled_late["actual_value"].notna().all()


def test_no_calibration_without_actual(ds):
    origins = data_mod.make_origins(ds, "cal", horizon=24, context=2048, max_origins=2)
    rec = data_mod.build_records(origins, 24, "unit-test", ds.ts)
    o = origins[0]
    partial = data_mod.backfill_actual(rec, ds.y, ds.ts, as_of=pd.Timestamp(ds.ts.iloc[o + 5]))
    scored = partial[partial["status"] == "scored"]
    assert scored["actual_value"].notna().all()
    assert len(scored) == 5  # 只有 5 个目标时间戳已到达


def test_origins_never_cross_segment(ds):
    for segment in ("val", "cal"):
        start, end = ds.bounds(segment)
        origins = data_mod.make_origins(ds, segment, horizon=24, context=2048)
        assert origins, f"{segment} 段没有可用起点"
        assert min(origins) >= start
        assert max(origins) + 24 < end
