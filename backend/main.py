"""FastAPI 入口（W4 最小闭环）。

启动：
    .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import db  # noqa: E402
from backend.api import datasets, experiments, forecasts, monitoring, system  # noqa: E402

app = FastAPI(title="Chronos 时序预测与可靠性监测平台", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(datasets.router)
app.include_router(forecasts.router)
app.include_router(monitoring.router)
app.include_router(experiments.router)
app.include_router(system.router)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


@app.get("/")
def root():
    return {"service": "chronos-reliability-system", "stage": "W4", "docs": "/docs"}
