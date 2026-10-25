"""校验 block bootstrap 的可复现性、区间包住点估计、以及配对差值。"""

import numpy as np

from backend.services import bootstrap


def _mae_fn(y, p):
    def f(idx):
        return float(np.abs(p[idx] - y[idx]).mean())

    return f


def test_bootstrap_is_reproducible():
    rng = np.random.default_rng(0)
    y = rng.normal(size=(64, 4))
    p = y + rng.normal(scale=0.3, size=(64, 4))
    fn = _mae_fn(y, p)

    a = bootstrap.bootstrap_ci(fn, 64, n_resamples=200, block_len=1, seed=7)
    b = bootstrap.bootstrap_ci(fn, 64, n_resamples=200, block_len=1, seed=7)
    assert a["lo"] == b["lo"] and a["hi"] == b["hi"]
    assert np.allclose(a["samples"], b["samples"])


def test_ci_brackets_point_estimate():
    rng = np.random.default_rng(1)
    y = rng.normal(size=(48, 6))
    p = y + rng.normal(scale=0.5, size=(48, 6))
    fn = _mae_fn(y, p)
    res = bootstrap.bootstrap_ci(fn, 48, n_resamples=300, block_len=2, seed=0)
    assert res["lo"] <= res["point"] <= res["hi"]


def test_paired_bootstrap_of_identical_models_is_zero():
    rng = np.random.default_rng(2)
    y = rng.normal(size=(32, 4))
    p = y + rng.normal(scale=0.2, size=(32, 4))
    fn = _mae_fn(y, p)
    res = bootstrap.paired_bootstrap_ci(fn, fn, 32, n_resamples=100, block_len=1, seed=0)
    assert abs(res["point"]) < 1e-12
    assert abs(res["lo"]) < 1e-12 and abs(res["hi"]) < 1e-12


def test_block_indices_wrap_around():
    rng = np.random.default_rng(3)
    idx = bootstrap.block_indices(10, 4, rng)
    assert idx.min() >= 0 and idx.max() < 10
    assert len(idx) % 4 == 0
