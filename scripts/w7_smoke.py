"""W7 端到端回归冒烟：真实 HTTP 走通「注册 → 预测 → 导出 → 校准 → 监测」。

用法：
    .\.venv\Scripts\python.exe scripts\w7_smoke.py
    .\.venv\Scripts\python.exe scripts\w7_smoke.py --port 8012

脚本会启动一个临时 uvicorn 进程，跑完后关闭，并把逐步结果写入
experiments/results/w7_smoke_report.json。退出码 0 表示全部通过。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "results"
EXPECTED_STAGES = ["dataset", "preprocess", "inference", "calibration", "monitoring"]
EXPECTED_STEPS = 11


def call(method: str, url: str, body: dict | None = None, timeout: float = 60) -> tuple[int, bytes]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def wait_health(base: str, proc: subprocess.Popen, log_path: Path, timeout: float = 180) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            tail = log_path.read_text(encoding="utf-8", errors="ignore")[-2000:]
            raise RuntimeError(f"服务启动失败（退出码 {proc.returncode}）：\n{tail}")
        try:
            status, _ = call("GET", f"{base}/api/health", timeout=3)
            if status == 200:
                return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(1)
    raise RuntimeError("等待 /api/health 超时")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8012)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"

    OUT.mkdir(parents=True, exist_ok=True)
    log_path = Path(tempfile.gettempdir()) / "chronos_w7_smoke_server.log"
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(args.port)],
        cwd=ROOT,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    steps: list[dict] = []

    def record(name: str, ok: bool, detail: str, started: float) -> None:
        steps.append(
            {
                "step": name,
                "ok": bool(ok),
                "detail": detail,
                "elapsed_s": round(time.time() - started, 2),
            }
        )
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    try:
        t0 = time.time()
        wait_health(base, proc, log_path)
        record("启动服务并健康检查", True, "GET /api/health → 200", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/summary")
        summary = json.loads(body)
        keys = [s["key"] for s in summary.get("stages", [])]
        ok = status == 200 and keys == EXPECTED_STAGES
        record("总览阶段状态", ok, f"stages={keys}", t0)

        t0 = time.time()
        status, body = call("POST", f"{base}/api/datasets/register-sample")
        ds = json.loads(body)
        ok = status == 200 and isinstance(ds.get("id"), int)
        record("注册样例数据集", ok, f"dataset_id={ds.get('id')} {ds.get('message', '')}".strip(), t0)
        dataset_id = ds.get("id")

        t0 = time.time()
        status, body = call("POST", f"{base}/api/forecasts", {"dataset_id": dataset_id, "horizon": 24}, timeout=900)
        fc = json.loads(body)
        points = fc.get("points") or []
        ok = status == 200 and fc.get("status") == "completed" and len(points) == 24 and fc.get("metrics")
        record(
            "创建预测任务",
            ok,
            f"forecast_id={fc.get('id')} status={fc.get('status')} points={len(points)} "
            f"MAE={fc.get('metrics', {}).get('mae') if fc.get('metrics') else None}",
            t0,
        )
        forecast_id = fc.get("id")

        t0 = time.time()
        status, body = call("GET", f"{base}/api/exports/{forecast_id}")
        lines = body.decode("utf-8").strip().splitlines()
        ok = status == 200 and lines and "horizon_h" in lines[0] and len(lines) == 25
        record("导出 CSV", ok, f"{len(lines)} 行（含表头）", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/calibration")
        cal = json.loads(body)
        ok = status == 200 and cal.get("available") and cal.get("evidence_scope") == "frozen_test_segment"
        h1_status = ((cal.get("hypotheses") or {}).get("H1") or {}).get("status")
        record(
            "校准结果接口",
            ok,
            f"scope={cal.get('evidence_scope')} combo={cal.get('combo')} H1={h1_status}",
            t0,
        )

        t0 = time.time()
        status, body = call("GET", f"{base}/api/calibration?combo=metro_h24")
        cal2 = json.loads(body)
        ok = status == 200 and cal2.get("combo") == "metro_h24" and cal2.get("dataset") == "metro"
        record("校准组合切换", ok, f"combo={cal2.get('combo')} dataset={cal2.get('dataset')}", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/model-comparison")
        mc = json.loads(body)
        model_names = [m["model"] for m in (mc.get("models") or [])]
        ok = status == 200 and bool(mc.get("available")) and len(model_names) == 3
        record("模型对比接口", ok, f"models={model_names}", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/monitoring/events")
        events = json.loads(body)
        ok = status == 200 and isinstance(events.get("items"), list)
        record("监测事件接口", ok, f"{len(events.get('items', []))} 条", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/monitoring/drift")
        drift = json.loads(body)
        ok = status == 200 and "available" in drift
        record("漂移回放接口", ok, f"available={drift.get('available')}", t0)

        t0 = time.time()
        status, body = call("GET", f"{base}/api/summary")
        summary = json.loads(body)
        inference = next(s for s in summary["stages"] if s["key"] == "inference")
        ok = status == 200 and inference["status"] in ("ok", "warn")
        record("预测后阶段状态", ok, f"inference={inference['status']}（{inference['detail']}）", t0)
    except Exception as exc:  # noqa: BLE001
        record("未捕获异常", False, str(exc), time.time())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()

    passed = sum(1 for s in steps if s["ok"])
    report = {
        "stage": "W7",
        "kind": "end_to_end_regression_smoke",
        "ran_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "base_url": base,
        "steps": steps,
        "passed": passed,
        "total": len(steps),
        "ok": passed == len(steps) and len(steps) == EXPECTED_STEPS,
    }
    (OUT / "w7_smoke_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{passed}/{len(steps)} 通过，报告写入 experiments/results/w7_smoke_report.json")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
