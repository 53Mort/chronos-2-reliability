"""预测任务与导出接口。"""

from __future__ import annotations

import io

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import db
from ..services import forecast_task

router = APIRouter(prefix="/api", tags=["forecasts"])


class ForecastRequest(BaseModel):
    dataset_id: int
    horizon: int = Field(default=24, ge=1, le=168)
    origin_ts: str | None = None


@router.post("/forecasts")
def create_forecast(req: ForecastRequest):
    try:
        fid = forecast_task.run_forecast(req.dataset_id, req.horizon, req.origin_ts)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"预测失败：{exc}") from exc
    return forecast_task.build_payload(fid)


@router.get("/forecasts")
def list_forecasts(limit: int = 50):
    return {"items": db.list_forecasts(limit)}


@router.get("/forecasts/{forecast_id}")
def get_forecast(forecast_id: int):
    try:
        return forecast_task.build_payload(forecast_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/exports/{forecast_id}")
def export_csv(forecast_id: int):
    payload = forecast_task.build_payload(forecast_id)
    df = pd.DataFrame(payload["points"])
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="forecast_{forecast_id}.csv"'},
    )
