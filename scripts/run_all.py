"""实验流水线：按依赖顺序复现 W1–W7 产物，并生成可追溯的结果清单。

用法：
    # 全量复现（默认不包含 W6：它会覆盖冻结测试段结果）
    .\.venv\Scripts\python.exe scripts\run_all.py

    # 只跑指定阶段
    .\.venv\Scripts\python.exe scripts\run_all.py --stages w7,tests

    # 允许重跑 W6（会重新解锁测试段，覆盖既有结果）
    .\.venv\Scripts\python.exe scripts\run_all.py --stages w6 --allow-test

    # 不运行任何脚本，只按磁盘现状重建清单
    .\.venv\Scripts\python.exe scripts\run_all.py --manifest-only

    # 核对磁盘产物与清单是否一致（论文交付前跑一次）
    .\.venv\Scripts\python.exe scripts\run_all.py --verify

产物：
    experiments/results/manifest.json   机器可读清单（环境、git、阶段、哈希）
    experiments/results/manifest.md     人读清单（阶段表 + 产物表 + 复现命令）
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as md
import json
import platform
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "results"
CONFIG = ROOT / "experiments" / "configs" / "primary.yaml"
MANIFEST_JSON = OUT / "manifest.json"
MANIFEST_MD = OUT / "manifest.md"
PY = sys.executable

INVENTORY_DIRS = ("experiments/results", "experiments/configs", "data/interim")
INVENTORY_SKIP = {"experiments/results/manifest.json", "experiments/results/manifest.md"}
PACKAGES = ("torch", "transformers", "chronos-forecasting", "pandas", "numpy", "scikit-learn", "fastapi", "uvicorn")


@dataclass
class Stage:
    name: str
    command: list[str]
    outputs: list[str]
    note: str = ""
    needs_test: bool = False
    elapsed_s: float | None = None
    exit_code: int | None = None


STAGES: list[Stage] = [
    Stage("prepare_household", [PY, "scripts/prepare_household.py"],
          ["data/interim/household_clean.parquet"], "UCI 原始 zip → 小时级 parquet"),
    Stage("splits", [PY, "scripts/build_splits.py"],
          ["experiments/configs/splits.json"], "缺失值处理 + 四段切分冻结"),
    Stage("prepare_metro", [PY, "scripts/prepare_metro.py"],
          ["data/interim/metro_clean.parquet", "experiments/configs/splits_metro.json"], "Metro 去重 + 裁剪断档"),
    Stage("w1", [PY, "scripts/w1_benchmark.py"],
          ["experiments/results/w1_benchmark.csv", "experiments/results/w1_benchmark_meta.json"], "context/模型网格基准"),
    Stage("w2", [PY, "scripts/w2_baselines.py"],
          ["experiments/results/baseline_comparison.csv", "experiments/results/w2_baseline_meta.json"], "验证段基线对比"),
    Stage("w3", [PY, "scripts/run_w3.py", "--n-resamples", "1000"],
          ["experiments/results/w3_metrics_summary.csv", "experiments/results/w3_bootstrap_ci.csv"], "滚动评估 + 校准分段"),
    Stage("w5", [PY, "scripts/run_w5.py", "--n-resamples", "1000"],
          ["experiments/results/w5_calibration_eval.csv", "experiments/results/w5_drift_summary.csv"], "校准自检 + 漂移回放"),
    Stage("w6", [PY, "scripts/run_w6.py", "--n-resamples", "1000"],
          ["experiments/results/main_results.csv", "experiments/results/hypotheses_final.json"],
          "冻结测试段主实验（覆盖既有结果）", needs_test=True),
    Stage("cal_v2", [PY, "scripts/run_calibration_v2.py"],
          ["experiments/results/calibration_v2_comparison.csv", "experiments/results/calibration_v2_meta.json"],
          "相位对齐校准（post-hoc，需要 W6 的测试预测）"),
    Stage("mon_v2", [PY, "scripts/run_monitoring_v2.py"],
          ["experiments/results/monitoring_v2_summary.csv", "experiments/results/monitoring_v2_hypothesis.json"],
          "小时级 L1 与 H3' 重检（post-hoc，30 次注入）"),
    Stage("w7", [PY, "scripts/w7_smoke.py"],
          ["experiments/results/w7_smoke_report.json"], "端到端回归冒烟"),
    Stage("tests", [PY, "-m", "pytest", "-q"], [], "单元测试"),
]

DEFAULT_STAGES = [s.name for s in STAGES if not s.needs_test]


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_entry(path: Path) -> dict:
    stat = path.stat()
    return {
        "path": rel(path),
        "bytes": int(stat.st_size),
        "sha256": sha256(path),
        "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
    }


def inventory() -> list[dict]:
    items = []
    for folder in INVENTORY_DIRS:
        base = ROOT / folder
        if not base.exists():
            continue
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            if rel(path) in INVENTORY_SKIP:
                continue
            items.append(file_entry(path))
    return items


def git_state() -> dict:
    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=20
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    head = git("rev-parse", "--short", "HEAD")
    staged = git("diff", "--cached", "--name-only")
    untracked = git("ls-files", "--others", "--exclude-standard")
    warnings = []
    if head is None:
        warnings.append("仓库尚无提交（git log 为空），清单无法绑定代码版本")
    if not (ROOT / ".gitignore").exists():
        warnings.append(".gitignore 不在工作区，未跟踪文件数包含 .venv/node_modules")
    return {
        "branch": git("branch", "--show-current"),
        "commit": head,
        "commit_available": head is not None,
        "staged_files": len(staged.splitlines()) if staged else 0,
        "untracked_files": len(untracked.splitlines()) if untracked else 0,
        "reason": None if head else "仓库尚无提交（git log 为空）",
        "warnings": warnings,
    }


def executable_path() -> str:
    """项目内虚拟环境只记录相对路径，避免把本机绝对路径写进公开产物。"""
    raw = Path(sys.executable).resolve()
    try:
        return raw.relative_to(ROOT).as_posix()
    except ValueError:
        return raw.name


def env_state() -> dict:
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = md.version(name)
        except md.PackageNotFoundError:
            packages[name] = None
    return {
        "python": platform.python_version(),
        "executable": executable_path(),
        "platform": platform.platform(),
        "packages": packages,
    }


def frozen_config() -> dict:
    entry = {"path": rel(CONFIG)}
    if CONFIG.exists():
        entry.update(file_entry(CONFIG))
        try:
            import yaml  # noqa: PLC0415

            data = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
            entry["combinations"] = data.get("combinations")
            entry["bootstrap"] = (data.get("evaluation") or {}).get("bootstrap")
            entry["alpha"] = (data.get("calibration") or {}).get("alpha")
        except Exception:  # noqa: BLE001
            entry["parsed"] = False
    return entry


def run_stage(stage: Stage) -> bool:
    print(f"\n=== [{stage.name}] {' '.join(stage.command[1:])}", flush=True)
    started = time.time()
    code = subprocess.run(stage.command, cwd=ROOT).returncode
    stage.exit_code = code
    stage.elapsed_s = round(time.time() - started, 2)
    missing = [p for p in stage.outputs if not (ROOT / p).exists()]
    status = "PASS" if code == 0 and not missing else "FAIL"
    print(f"--- [{stage.name}] {status}  {stage.elapsed_s}s", flush=True)
    if missing:
        print(f"    缺少预期产物：{missing}", flush=True)
    return status == "PASS"


def build_manifest(ran: list[Stage], skipped: list[str], allow_test: bool) -> dict:
    return {
        "manifest_version": 1,
        "project": "chronos-reliability-system",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment": env_state(),
        "git": git_state(),
        "frozen_config": frozen_config(),
        "seeds": {
            "bootstrap_seed": 0,
            "bootstrap_resamples": 1000,
            "hgb_random_state": 0,
            "source": "run_w3.py / run_w6.py 固定 seed=0；HGB 参数取自 primary.yaml",
        },
        "test_segment": {
            "allow_test": allow_test,
            "w6_rerun": any(s.name == "w6" for s in ran),
            "policy": "测试段只允许按预注册流程解锁；run_all 默认跳过 w6",
        },
        "stages_ran": [
            {
                "name": s.name,
                "command": " ".join(
                    [r".\.venv\Scripts\python.exe", *s.command[1:]] if s.command[0] == PY else s.command
                ),
                "exit_code": s.exit_code,
                "elapsed_s": s.elapsed_s,
                "outputs": s.outputs,
                "note": s.note,
            }
            for s in ran
        ],
        "stages_skipped": skipped,
        "artifacts": inventory(),
    }


def write_manifest(manifest: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    MANIFEST_JSON.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 实验结果清单（自动生成）",
        "",
        f"- 生成时间：{manifest['generated_at']}",
        f"- Python：{manifest['environment']['python']}（{manifest['environment']['platform']}）",
        f"- git：`{manifest['git']['commit'] or '无提交'}`"
        f"（分支 {manifest['git']['branch']}，未跟踪文件 {manifest['git']['untracked_files']} 个）",
        f"- 冻结配置：`{manifest['frozen_config']['path']}`"
        f"（SHA-256 `{manifest['frozen_config'].get('sha256', '')[:12]}`）",
        f"- 产物数量：{len(manifest['artifacts'])}",
        "",
    ]
    if manifest["git"].get("warnings"):
        lines += ["> 注意：" + "；".join(manifest["git"]["warnings"]), ""]

    lines += [
        "## 复现命令",
        "",
        "```powershell",
        ".\\.venv\\Scripts\\python.exe scripts\\run_all.py"
        + (" --allow-test" if manifest["test_segment"]["allow_test"] else ""),
        "```",
        "",
        (
            "- 本次运行阶段：" + "、".join(s["name"] for s in manifest["stages_ran"])
            + "（其余产物来自此前运行，清单记录的是当前磁盘状态）"
            if manifest["stages_ran"]
            else "- 本次仅重建清单，未运行任何脚本。"
        ),
        "",
    ]

    if manifest["stages_ran"]:
        lines += [
            "| 阶段 | 命令 | 退出码 | 耗时(s) |",
            "|---|---|---:|---:|",
        ]
        for s in manifest["stages_ran"]:
            lines.append(f"| {s['name']} | `{s['command']}` | {s['exit_code']} | {s['elapsed_s']} |")
        lines.append("")

    lines += [
        "## 产物",
        "",
        "| 文件 | 大小(KB) | SHA-256 | 修改时间 |",
        "|---|---:|---|---|",
    ]
    for a in manifest["artifacts"]:
        lines.append(
            f"| `{a['path']}` | {a['bytes'] / 1024:.1f} | `{a['sha256'][:16]}` | {a['modified_at']} |"
        )

    lines += [
        "",
        "## 说明",
        "",
        "- W6 会解锁并一次性消费冻结测试段，默认不在流水线中重跑；需要时加 `--allow-test`。",
        "- 清单只覆盖 `experiments/results`、`experiments/configs`、`data/interim`；`data/raw` 原始下载件不参与哈希。",
        "- 复核一致性：`scripts/run_all.py --verify`。",
    ]
    MANIFEST_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify() -> int:
    if not MANIFEST_JSON.exists():
        print("找不到 manifest.json，请先运行 run_all.py")
        return 1
    old = json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
    old_map = {a["path"]: a["sha256"] for a in old.get("artifacts", [])}
    new_map = {a["path"]: a["sha256"] for a in inventory()}

    changed = sorted(p for p in old_map if p in new_map and old_map[p] != new_map[p])
    missing = sorted(p for p in old_map if p not in new_map)
    added = sorted(p for p in new_map if p not in old_map)

    print(f"清单产物 {len(old_map)} 个，磁盘产物 {len(new_map)} 个")
    for title, items in (("内容变化", changed), ("文件缺失", missing), ("清单外新增", added)):
        print(f"{title}：{len(items)}")
        for p in items[:20]:
            print(f"  - {p}")
        if len(items) > 20:
            print(f"  ... 其余 {len(items) - 20} 个")
    ok = not changed and not missing
    print("核对通过：磁盘产物与清单一致" if ok else "核对未通过：请确认是否有未登记的重跑或手工改动")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="复现 W1–W7 并生成结果清单")
    parser.add_argument("--stages", default="", help="逗号分隔的阶段名，默认除 w6 外全部；all 表示全部可运行阶段")
    parser.add_argument("--allow-test", action="store_true", help="允许重跑 w6（会覆盖冻结测试段结果）")
    parser.add_argument("--manifest-only", action="store_true", help="只重建清单，不运行脚本")
    parser.add_argument("--verify", action="store_true", help="核对磁盘产物与现有清单")
    parser.add_argument("--list", action="store_true", help="列出所有阶段")
    args = parser.parse_args()

    if args.list:
        for s in STAGES:
            flag = "（需要 --allow-test）" if s.needs_test else ""
            print(f"{s.name:20s} {s.note}{flag}")
        return 0

    if args.verify:
        return verify()

    if args.manifest_only:
        ran, skipped = [], [s.name for s in STAGES]
    else:
        if args.stages.strip().lower() == "all":
            selected = [s.name for s in STAGES]
        elif args.stages.strip():
            selected = [x.strip() for x in args.stages.split(",") if x.strip()]
        else:
            selected = list(DEFAULT_STAGES)

        unknown = [x for x in selected if x not in {s.name for s in STAGES}]
        if unknown:
            print(f"未知阶段：{unknown}；可用阶段见 --list")
            return 2

        ran, skipped = [], []
        for stage in STAGES:
            if stage.name not in selected:
                skipped.append(stage.name)
                continue
            if stage.needs_test and not args.allow_test:
                print(f"[跳过] {stage.name}：需要 --allow-test（会覆盖冻结测试段结果）")
                skipped.append(stage.name)
                continue
            if not run_stage(stage):
                print(f"\n阶段 {stage.name} 失败，流水线中止；已运行部分仍会写入清单")
                ran.append(stage)
                write_manifest(build_manifest(ran, skipped, args.allow_test))
                return 1
            ran.append(stage)

    manifest = build_manifest(ran, skipped, args.allow_test)
    write_manifest(manifest)

    print("\n===== 结果清单 =====")
    print(f"阶段：{len(ran)} 个已运行，{len(skipped)} 个跳过")
    for s in ran:
        print(f"  {s.name:20s} exit={s.exit_code}  {s.elapsed_s}s")
    if skipped:
        print(f"跳过：{', '.join(skipped)}")
    print(f"产物：{len(manifest['artifacts'])} 个文件已登记哈希")
    print(f"清单：{rel(MANIFEST_JSON)} / {rel(MANIFEST_MD)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
