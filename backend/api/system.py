"""系统级接口：总览统计、阶段状态与健康检查。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from .. import db
from ..services import forecasting

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "experiments" / "results"

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"status": "ok"}


def _stage(key: str, label: str, status: str, detail: str) -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail}


def _stages(data: dict) -> list[dict]:
    """把总览统计与离线产物映射成 5 个流程节点的真实状态。"""
    datasets = db.list_datasets()
    files_ok = sum(1 for d in datasets if Path(d["path"]).exists())
    w6_ready = (RESULTS / "coverage_results.csv").exists() and (RESULTS / "calibration_tables_test.csv").exists()
    w5_ready = (RESULTS / "w5_calibration_eval.csv").exists()

    if data["datasets"] == 0:
        dataset_stage = _stage("dataset", "数据集", "idle", "尚未注册数据集")
    else:
        dataset_stage = _stage("dataset", "数据集", "ok", f"{data['datasets']} 个数据集")

    if not datasets:
        preprocess = _stage("preprocess", "预处理", "idle", "尚无可预处理的数据")
    elif files_ok == len(datasets):
        preprocess = _stage("preprocess", "预处理", "ok", f"{files_ok}/{len(datasets)} 个数据文件可用")
    else:
        preprocess = _stage("preprocess", "预处理", "warn", f"{files_ok}/{len(datasets)} 个数据文件可用")

    if data["forecasts"] == 0:
        inference = _stage("inference", "Chronos-2 推理", "idle", "尚无预测任务")
    elif data["failed"]:
        inference = _stage("inference", "Chronos-2 推理", "warn", f"{data['completed']} 成功 / {data['failed']} 失败")
    elif data["completed"]:
        inference = _stage("inference", "Chronos-2 推理", "ok", f"{data['completed']} 个任务全部完成")
    else:
        inference = _stage("inference", "Chronos-2 推理", "warn", "有任务正在运行")

    if w6_ready:
        calibration = _stage("calibration", "区间校准/评估", "ok", "W6 冻结测试段结果可用")
    elif w5_ready:
        calibration = _stage("calibration", "区间校准/评估", "warn", "仅有校准段自检结果")
    else:
        calibration = _stage("calibration", "区间校准/评估", "idle", "尚未生成校准结果")

    if data["monitoring_events"]:
        monitoring = _stage("monitoring", "可靠性监测", "ok", f"{data['monitoring_events']} 条 L1/L2 事件")
    else:
        monitoring = _stage("monitoring", "可靠性监测", "idle", "尚无监测事件")

    return [dataset_stage, preprocess, inference, calibration, monitoring]


@router.get("/summary")
def summary():
    data = db.summary()
    data["model"] = {
        "id": forecasting.FROZEN["model_id"],
        "context_length": forecasting.FROZEN["context_length"],
        "device": forecasting.FROZEN["device"],
    }
    data["stages"] = _stages(data)
    return data
