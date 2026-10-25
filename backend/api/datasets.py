"""数据集相关接口：样例注册、CSV 上传、列表。"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile

from .. import db

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PATH = ROOT / "data" / "interim" / "household_clean.parquet"
SPLITS_FILE = ROOT / "experiments" / "configs" / "splits.json"
UPLOAD_DIR = ROOT / "data" / "uploads"

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _metadata(df: pd.DataFrame, name: str, path: Path, target: str) -> dict:
    return {
        "name": name,
        "path": str(path),
        "target": target,
        "n_rows": int(len(df)),
        "start_ts": str(df["timestamp"].iloc[0]),
        "end_ts": str(df["timestamp"].iloc[-1]),
    }


@router.get("")
def list_datasets():
    return {"items": db.list_datasets()}


@router.post("/register-sample")
def register_sample():
    """注册内置样例（Household 小时级），默认起点取验证段第一个可用点。"""
    if not SAMPLE_PATH.exists():
        raise HTTPException(400, "样例数据不存在，请先运行 scripts/prepare_household.py 与 build_splits.py")

    existing = [d for d in db.list_datasets() if Path(d["path"]) == SAMPLE_PATH]
    if existing:
        return {"id": existing[0]["id"], "message": "样例已存在"}

    df = pd.read_parquet(SAMPLE_PATH).sort_values("timestamp").reset_index(drop=True)
    splits = json.loads(SPLITS_FILE.read_text(encoding="utf-8"))
    val_start = splits["segments"]["val"]["row_start"]
    meta = _metadata(df, "Household 小时级（样例）", SAMPLE_PATH, "Global_active_power")
    dataset_id = db.insert_dataset(**meta, default_origin_ts=str(df["timestamp"].iloc[val_start]))
    return {"id": dataset_id, "message": "样例注册成功"}


@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    """上传 CSV：需包含 timestamp 与 y（或 target / Global_active_power）两列。"""
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "文件为空")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    tmp = UPLOAD_DIR / f"upload_{uuid.uuid4().hex}.csv"
    tmp.write_bytes(raw)

    try:
        df = pd.read_csv(tmp)
    except Exception as exc:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"CSV 解析失败：{exc}") from exc

    cols = {c.lower(): c for c in df.columns}
    ts_col = next((cols[k] for k in ("timestamp", "time", "date", "datetime") if k in cols), None)
    y_col = next(
        (cols[k] for k in ("y", "target", "global_active_power", "value") if k in cols),
        None,
    )
    if ts_col is None or y_col is None:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "缺少时间列或数值列（需要 timestamp + y）")

    df = df[[ts_col, y_col]].rename(columns={ts_col: "timestamp", y_col: "y"})
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["y"] = pd.to_numeric(df["y"], errors="coerce")
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").drop_duplicates("timestamp")
    if len(df) < 300:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"有效行数过少（{len(df)}），至少需要 300 行")

    df["is_imputed"] = False
    out = UPLOAD_DIR / f"upload_{uuid.uuid4().hex}.parquet"
    df.reset_index(drop=True).to_parquet(out, index=False)
    tmp.unlink(missing_ok=True)

    meta = _metadata(df.reset_index(drop=True), file.filename or "上传数据集", out, "y")
    dataset_id = db.insert_dataset(**meta, default_origin_ts=None)
    return {"id": dataset_id, "rows": int(len(df)), "message": "上传成功"}
