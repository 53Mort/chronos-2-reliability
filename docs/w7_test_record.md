# W7 测试记录

> 日期：2026-10-25　环境：见 `docs/environment.md`（RTX 3060 Laptop 6GB / Python 3.11.9 / Node 18+）
> 对应方案 W7 验收标准：跨域结果、3D 节点状态来自后端、WebGL 关闭时的 2D 降级、核心流程在无 3D 时仍可完成、回归测试记录。

## 1. 结论速览

| 验收项 | 结论 | 证据 |
|---|---|---|
| 跨域外部验证 | 通过 | W6 `metro_h24`（`main_results.csv`、`paired_diff.csv`） |
| 3D 节点状态来自后端 | 通过（数据链路） | `/api/summary` 的 `stages` → `DataFlowScene` 颜色与文字 |
| 2D 降级可用 | 通过（人工确认） | 浏览器打开 `/?fallback=1`，见第 4 节 |
| 无 3D 时核心流程可完成 | 通过 | 端到端冒烟 11/11（W7 时为 9 步，后续扩展 2 步） |
| 回归测试记录 | 通过 | 47 个单元测试 + 11 步 HTTP 冒烟 |

## 2. 自动化回归

### 2.1 单元与接口测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# 31 passed（约 2s）
```

覆盖：时间切分与 purge、未来信息泄漏、共形校准阶数 `k=ceil((n_cal+1)(1-α))`、block bootstrap、L1/L2 监测、预测封装（含 H>24 的季节项平铺）。

### 2.2 端到端 HTTP 冒烟

```powershell
.\.venv\Scripts\python.exe scripts\w7_smoke.py
```

脚本会启动临时 uvicorn（默认 :8012）、按真实 HTTP 走完整流程，结束后关闭服务，并写出 `experiments/results/w7_smoke_report.json`。

| # | 步骤 | 结果 | 明细 | 耗时 |
|---:|---|---|---|---:|
| 1 | 启动服务并健康检查 | PASS | `GET /api/health → 200` | 3.07s |
| 2 | 总览阶段状态 | PASS | `stages=[dataset, preprocess, inference, calibration, monitoring]` | 0.01s |
| 3 | 注册样例数据集 | PASS | `dataset_id=1`（样例已存在则复用） | 0.01s |
| 4 | 创建预测任务 | PASS | `forecast_id=2`，`completed`，24 点，MAE=0.7797 | 9.93s |
| 5 | 导出 CSV | PASS | 25 行（表头 + 24 点） | 0.01s |
| 6 | 校准结果接口 | PASS | `scope=frozen_test_segment`，`combo=household_h24`，`H1=supported` | 0.02s |
| 7 | 监测事件接口 | PASS | 15 条 | 0.00s |
| 8 | 漂移回放接口 | PASS | `available=True` | 0.03s |
| 9 | 预测后阶段状态 | PASS | `inference=ok（2 个任务全部完成）` | 0.01s |

合计 **9/9 通过**。

> 后续（同日）为校准组合切换与模型对比各加了一步，冒烟现为 11 步且全部通过；上表保留 W7 当时的记录。单元测试同期从 31 增至 47。

## 3. 3D 总览：节点状态来自后端

`/api/summary` 新增 `stages`，每个节点由后端按真实状态计算，前端只做着色，不做任何推断。

| 节点 key | 显示名 | 后端数据源 | 状态规则 | 本次实测 |
|---|---|---|---|---|
| `dataset` | 数据集 | `datasets` 表计数 | 0 → idle；>0 → ok | ok，1 个数据集 |
| `preprocess` | 预处理 | 各数据集 `path` 是否存在 | 全部存在 → ok；部分缺失 → warn；无数据 → idle | ok，1/1 可用 |
| `inference` | Chronos-2 推理 | `forecasts` 表的 completed/failed | 有失败 → warn；全部完成 → ok；无任务 → idle | ok，2 个任务完成 |
| `calibration` | 区间校准/评估 | `experiments/results/coverage_results.csv` + `calibration_tables_test.csv` | W6 结果存在 → ok；仅 W5 → warn；都没有 → idle | ok，W6 结果可用 |
| `monitoring` | 可靠性监测 | `monitoring_events` 计数 | >0 → ok；0 → idle | ok，15 条事件 |

颜色映射：`ok #45d6a3`、`warn #ffb84d`、`error #ff6b6b`、`idle #4f9cff`。
接口实测输出（`GET /api/summary`）：5 个节点全部 `ok`，`detail` 为中文状态说明。

## 4. 2D 降级

**触发条件**

1. `new THREE.WebGLRenderer()` 抛错（真实 WebGL 不可用，原有逻辑）；
2. URL 带 `?fallback=1`（本次新增，用于可复现地验证降级路径）。

**复现步骤**

1. 启动后端与前端（见第 5 节）；
2. 打开 `http://localhost:5173/?fallback=1`；
3. 预期：数据流拓扑面板没有 canvas，改为 5 个纵向节点（序号 + 节点名 + 后端状态说明），底部提示「当前以 2D 节点视图呈现（WebGL 不可用或已强制降级）；预测、校准与导出功能不受影响。」；
4. 再访问 `http://localhost:5173/`，预期恢复 WebGL 画布。

**当前状态：通过（2026-10-25 人工确认）。** 用户已在浏览器中打开 `/?fallback=1`，确认进入 2D 节点列表且核心流程不受影响。TRAE 浏览器扩展仍返回 `Failed to connect to TRAE Chrome extension (os error 10061)`，因此截图与自动化断言无法由工具完成，结论以人工确认为准。

补充：W7 之后 3D 场景做过一次升级（星空背景、地面网格、发光晶体 + 旋转环、流动粒子、轨道控制、点击节点看后端状态），**降级路径未改动**；`npm run typecheck` 与 `npm run build` 均通过。

## 5. 复现命令

```powershell
# 后端
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 前端（默认代理到 8000；端口被占用时改指其它后端端口）
cd frontend
$env:VITE_API_TARGET='http://127.0.0.1:8012'
npm run dev -- --port 5174
```

## 6. 未完成项与注意事项

1. **2D 降级的视觉确认**需要在浏览器里人工看一眼（`/?fallback=1`），确认后把本节状态改为"通过"。
2. 机器上 8000 端口当前被一个非本项目 `.venv` 的 python 进程占用，它运行的仍是旧代码（`/api/summary` 没有 `stages` 字段）。需要在浏览器里看到新节点状态，必须先停掉该进程并用 `.venv` 重新启动后端。
3. 3D 场景的几何与材质本次未改动，只把节点来源从两个计数改为后端 `stages`；若浏览器恢复可用，建议补一张 `/` 与 `/?fallback=1` 的对照截图。
