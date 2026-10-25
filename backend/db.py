"""SQLite 存储层（W4 最小闭环）。

表设计对应“预测—真实值回填”的生命周期：
- forecasts 保存一次任务（模型、起点、步长、状态、指标）
- forecast_points 保存逐点结果，actual_value 在真实值到达后才写入
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    target TEXT NOT NULL,
    n_rows INTEGER NOT NULL,
    start_ts TEXT NOT NULL,
    end_ts TEXT NOT NULL,
    default_origin_ts TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL,
    model TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    origin_ts TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    metrics_json TEXT,
    error TEXT,
    FOREIGN KEY (dataset_id) REFERENCES datasets(id)
);

CREATE TABLE IF NOT EXISTS forecast_points (
    forecast_id INTEGER NOT NULL,
    horizon_h INTEGER NOT NULL,
    target_ts TEXT NOT NULL,
    y_pred REAL,
    q05 REAL,
    q50 REAL,
    q95 REAL,
    actual_value REAL,
    status TEXT NOT NULL,
    FOREIGN KEY (forecast_id) REFERENCES forecasts(id)
);

CREATE INDEX IF NOT EXISTS idx_points_fid ON forecast_points(forecast_id);

CREATE TABLE IF NOT EXISTS monitoring_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    layer TEXT NOT NULL,
    scenario TEXT NOT NULL,
    event_ts TEXT,
    statistic REAL,
    threshold REAL,
    latency_steps INTEGER,
    detail TEXT,
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def list_datasets() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM datasets ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def get_dataset(dataset_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    return dict(row) if row else None


def insert_dataset(name, path, target, n_rows, start_ts, end_ts, default_origin_ts) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO datasets (name, path, target, n_rows, start_ts, end_ts, default_origin_ts, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, path, target, n_rows, start_ts, end_ts, default_origin_ts, now()),
        )
        return int(cur.lastrowid)


def insert_forecast(dataset_id, model, horizon, origin_ts) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO forecasts (dataset_id, model, horizon, origin_ts, status, created_at)
               VALUES (?, ?, ?, ?, 'running', ?)""",
            (dataset_id, model, horizon, origin_ts, now()),
        )
        return int(cur.lastrowid)


def finish_forecast(forecast_id: int, status: str, metrics: dict | None, error: str | None) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE forecasts SET status = ?, metrics_json = ?, error = ?, finished_at = ? WHERE id = ?",
            (status, json.dumps(metrics, ensure_ascii=False) if metrics else None, error, now(), forecast_id),
        )


def insert_points(forecast_id: int, points: list[dict]) -> None:
    with connect() as conn:
        conn.executemany(
            """INSERT INTO forecast_points
               (forecast_id, horizon_h, target_ts, y_pred, q05, q50, q95, actual_value, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    forecast_id,
                    p["horizon_h"],
                    p["target_ts"],
                    p["y_pred"],
                    p["q05"],
                    p["q50"],
                    p["q95"],
                    p["actual_value"],
                    p["status"],
                )
                for p in points
            ],
        )


def list_forecasts(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT f.*, d.name AS dataset_name
               FROM forecasts f JOIN datasets d ON d.id = f.dataset_id
               ORDER BY f.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["metrics"] = json.loads(item.pop("metrics_json")) if item.get("metrics_json") else None
        out.append(item)
    return out


def get_forecast(forecast_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """SELECT f.*, d.name AS dataset_name, d.path AS dataset_path
               FROM forecasts f JOIN datasets d ON d.id = f.dataset_id WHERE f.id = ?""",
            (forecast_id,),
        ).fetchone()
        if not row:
            return None
        points = conn.execute(
            "SELECT * FROM forecast_points WHERE forecast_id = ? ORDER BY horizon_h", (forecast_id,)
        ).fetchall()
    item = dict(row)
    item["metrics"] = json.loads(item.pop("metrics_json")) if item.get("metrics_json") else None
    item["points"] = [dict(p) for p in points]
    return item


def clear_monitoring_events() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM monitoring_events")


def insert_monitoring_event(event: dict) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO monitoring_events
               (layer, scenario, event_ts, statistic, threshold, latency_steps, detail, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event["layer"],
                event["scenario"],
                event.get("event_ts"),
                event.get("statistic"),
                event.get("threshold"),
                event.get("latency_steps"),
                event.get("detail"),
                now(),
            ),
        )


def list_monitoring_events(limit: int = 200) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM monitoring_events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def summary() -> dict:
    with connect() as conn:
        n_ds = conn.execute("SELECT COUNT(*) c FROM datasets").fetchone()["c"]
        n_fc = conn.execute("SELECT COUNT(*) c FROM forecasts").fetchone()["c"]
        n_ok = conn.execute("SELECT COUNT(*) c FROM forecasts WHERE status='completed'").fetchone()["c"]
        n_fail = conn.execute("SELECT COUNT(*) c FROM forecasts WHERE status='failed'").fetchone()["c"]
        n_events = conn.execute("SELECT COUNT(*) c FROM monitoring_events").fetchone()["c"]
        last = conn.execute(
            "SELECT id, model, status, created_at FROM forecasts ORDER BY id DESC LIMIT 1"
        ).fetchone()
        daily = conn.execute(
            """SELECT substr(created_at, 1, 10) AS date,
                      SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed,
                      SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed
               FROM forecasts GROUP BY date ORDER BY date DESC LIMIT 7"""
        ).fetchall()
        metric_rows = conn.execute(
            "SELECT metrics_json FROM forecasts WHERE status='completed' AND metrics_json IS NOT NULL"
        ).fetchall()

    metrics = [json.loads(r["metrics_json"]) for r in metric_rows]
    avg_mae = _mean([m.get("mae") for m in metrics])
    avg_pinball = _mean([m.get("pinball_mean") for m in metrics])
    avg_coverage = _mean([m.get("coverage") for m in metrics])

    return {
        "datasets": n_ds,
        "forecasts": n_fc,
        "completed": n_ok,
        "failed": n_fail,
        "monitoring_events": n_events,
        "last_forecast": dict(last) if last else None,
        "daily": [dict(r) for r in reversed(daily)],
        "avg_mae": avg_mae,
        "avg_pinball": avg_pinball,
        "avg_coverage": avg_coverage,
    }


def _mean(values: list) -> float | None:
    nums = [float(v) for v in values if v is not None]
    return round(sum(nums) / len(nums), 4) if nums else None
