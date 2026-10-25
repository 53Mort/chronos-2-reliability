# 用户手册

> 版本：v1.0　最后更新：2026-10-25
> 说明：本文件对应 v1.0 冻结基线；界面截图见 `docs/screenshots/`，完整实验口径见 `experiments/results/failure_analysis.md` 与 `manifest.md`。

## 1. 系统做什么

Chronos 时序预测与可靠性监测平台把一次预测拆成三段可核查的流程：

1. **预测**：用 Amazon Chronos-2（120M）对单变量小时级序列做零样本多步预测，输出中位数与 5%/95% 分位数；
2. **可靠性**：用校准段的共形分数修正 90% 区间，并报告覆盖率、宽度与 95% 置信区间；
3. **监测**：L1 看输入分布是否异常（预测发布时即可计算），L2 看已回填真实值的误差是否退化。

系统只做"单序列、单任务"的演示与核查，不是生产级调度平台；批量实验由 `scripts/` 下的离线脚本完成，结果写入 `experiments/results/`。

## 2. 环境要求

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（PowerShell 5+） |
| Python | 3.11.x（使用项目内 `.venv`） |
| Node.js | 18+（仅前端需要） |
| GPU | 可选。无 GPU 时把 `backend/services/forecasting.py` 的 `FROZEN["device"]` 改为 `cpu` |
| 磁盘 | 约 3 GB（含模型权重与数据） |

首次安装：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`transformers` 必须为 **4.57.x**。5.x 与 torch 2.5.1 不兼容，会静默禁用 PyTorch 并报 `NameError: name 'nn' is not defined`。

## 3. 准备数据

```powershell
.\.venv\Scripts\python.exe scripts\prepare_household.py   # UCI 家庭用电 → data/interim/household_clean.parquet
.\.venv\Scripts\python.exe scripts\build_splits.py        # 生成 experiments/configs/splits.json（train/val/cal/test）
.\.venv\Scripts\python.exe scripts\prepare_metro.py       # 可选：Metro 交通流量 → data/interim/metro_clean.parquet
```

切分结果与缺失处理规则见 `docs/data_dictionary.md`。切分一旦生成即冻结，不要为了指标好看重新切分。

## 4. 启动系统

**终端 A（后端，端口 8000）**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

首次启动会自动创建 `data/app.db`（SQLite）。接口文档：<http://127.0.0.1:8000/docs>；健康检查：`GET /api/health`。

**终端 B（前端，端口 5173）**

```powershell
cd frontend
npm install
npm run dev
```

浏览器打开 <http://localhost:5173>。前端通过 Vite 代理把 `/api` 转发到 `127.0.0.1:8000`，两个端口都不要改。

## 5. 页面说明

| 页面 | 路由 | 用法 |
|---|---|---|
| 系统总览 | `/` | 数据集/任务/指标/告警统计，最近一次任务的预测曲线与区间，系统状态与近 7 天调用统计，最近任务表 |
| 数据集管理 | `/datasets` | 注册内置 Household 样例，或上传 CSV（需含 `timestamp` 与 `y` 两列，至少 300 行）；查看时间范围、频率、缺失率、数据预览与质量检查 |
| 预测分析 | `/forecast` | 选择数据集、步长 H（1–168）与预测起点 → 「运行预测」；查看 MAE/RMSE/Pinball/推理耗时、曲线与逐点表；「导出 CSV」下载结果 |
| 模型对比 | `/comparison` | 冻结测试段上 Chronos-2 与两个基线的 MAE/RMSE/Pinball/覆盖率对比、核心指标柱状图、逐 horizon 损失趋势与配对 bootstrap 显著性 |
| 区间可靠性 | `/reliability` | 原始 vs 校准覆盖率、宽度、95% CI、H1/H2/H3 判定与逐 horizon 的 `n_cal/k/q`；顶部可切换 `household_h24 / household_h48 / metro_h24`，并可用「在线拟合（校准段）」现场重算阈值（不接触测试段） |
| 漂移监测 | `/monitoring` | monitoring_v2 的小时级 L1 结果（四种变体）、L2 延迟、H3' 场景判定与事件记录 |
| 告警事件 | `/alerts` | 全部 L1/L2 告警，可按层次/场景筛选 |
| 实验记录 | `/history` | 历史预测任务列表，可跳转回「预测分析」查看详情 |
| 系统设置 | `/settings` | 只读配置：模型冻结参数、数据切分、路径与评测口径 |
| 可视化大屏 | `/screen` | 1920×1080 全屏展示：6 项 KPI、预测曲线、3D 数据流拓扑、3D 逐 horizon 柱阵、假设判定、覆盖率仪表、漂移监测；每 22 秒自动轮播三个实验组合 |

## 6. 常用 API

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/summary` | 数据集/预测/监测事件计数、近 7 天调用统计与平均指标 |
| GET | `/api/datasets` | 数据集列表 |
| GET | `/api/datasets/{id}/preview` | 数据预览（最近 N 点）与质量检查 |
| POST | `/api/datasets/register-sample` | 注册内置样例 |
| POST | `/api/datasets/upload` | 上传 CSV（multipart，字段名 `file`） |
| POST | `/api/forecasts` | 创建预测任务，body `{"dataset_id":1,"horizon":24,"origin_ts":"2010-02-11 15:00:00"}` |
| GET | `/api/forecasts/{id}` | 查询单次任务（含逐点结果与指标） |
| GET | `/api/exports/{id}` | 导出该任务的 CSV |
| GET | `/api/calibration?combo=` | 冻结测试段的校准对比、逐 horizon 参数与 H1/H2/H3 判定 |
| GET | `/api/calibration/fit?dataset=&horizon=` | 在线拟合：只用校准段重算阈值（进程内缓存） |
| GET | `/api/model-comparison?combo=` | 模型主表、配对差异与逐 horizon 结果 |
| GET | `/api/settings` | 只读配置：模型冻结参数、路径、切分与评测口径 |
| GET | `/api/monitoring/events` | L1/L2 事件 |
| GET | `/api/monitoring/drift` | monitoring_v2 漂移结果（缺失时回退 W5 预演） |

示例：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/datasets/register-sample
curl.exe -X POST http://127.0.0.1:8000/api/forecasts -H "Content-Type: application/json" -d "{\"dataset_id\":1,\"horizon\":24}"
```

## 7. 离线实验脚本

| 脚本 | 作用 |
|---|---|
| `scripts/run_all.py` | **实验流水线**：按依赖顺序复现 W1–W7，并生成 `experiments/results/manifest.json` 与 `manifest.md`（环境、git 状态、阶段命令、产物 SHA-256）。`--manifest-only` 只重建清单，`--verify` 核对产物是否被改动，`--allow-test` 才允许重跑 W6 |
| `scripts/w0_smoke.py` | 单次预测冒烟 |
| `scripts/w1_benchmark.py` | context/模型网格基准 |
| `scripts/w2_baselines.py` | 验证段基线对比 |
| `scripts/run_w3.py` | 滚动评估、校准分段、配对 bootstrap |
| `scripts/run_w5.py` | 校准 + 漂移回放 + 假设预览 |
| `scripts/run_w6.py` | **冻结测试段主实验**（会解锁测试段，只允许按预注册流程运行） |
| `scripts/run_calibration_v2.py` | 相位对齐校准的 post-hoc 对照（逐小时起点 + 按目标钟点分桶），不替换 W6 结论 |
| `scripts/run_monitoring_v2.py` | 小时级 L1（window24/window6/ewma6/cusum）与 10 个注入点的 H3' 重检，不改变 H3 原判定 |
| `scripts/w7_smoke.py` | 端到端回归冒烟：注册 → 预测 → 导出 → 校准 → 监测，结果写入 `experiments/results/w7_smoke_report.json` |

单元测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 8. 已知限制与注意事项

1. **测试段是冻结资产**：`backend/services/data.py` 的 `assert_usable()` 默认拒绝读取 test 段，只有显式传 `allow_test=True` 才能访问。不要在普通分析里打开它。
2. **逐 horizon 校准的有效性依赖段起点同相位**：Household 校准段起点 11:00、测试段 15:00，4 小时相位差会让夜间低谷的 `q` 贴错位置，详见 `failure_analysis.md` 的 F1。
3. **默认只报告三类数字**：总覆盖率、逐 horizon 覆盖率、起点级覆盖率分布。单看平均值会高估可靠性（F4）。
4. **模型自适应会削弱 L2**：Chronos-2 在 2–3 个观测内跟随水平漂移，L2 可能长期不触发（F3）。
5. **CSV 上传**：时间列支持 `timestamp/time/date/datetime`，数值列支持 `y/target/value/global_active_power`；重复时间戳按首个保留，缺失值不插值。
6. **端口冲突**：8000 或 5173 被占用时先关闭占用进程；同时改了端口需同步修改 `frontend/vite.config.ts` 的 proxy target。
7. **重置状态**：删除 `data/app.db` 后重启后端即可清空数据集、任务与监测事件（不会删除 parquet 数据）。

## 9. 术语

| 术语 | 含义 |
|---|---|
| origin（预测起点） | 只使用该时刻及之前的数据做预测 |
| horizon（H） | 向前预测的步数（小时） |
| 覆盖率 | 真实值落入 [q05, q95] 的比例，目标 0.90 |
| `q` | 逐 horizon 的共形扩张量，`k = ceil((n_cal+1)(1-α))` 决定取第 k 大的分数 |
| L1 / L2 | 输入分布风险 / 已回填误差确认 |
| purge gap | 校准起点 + H 必须早于测试段第一个目标时刻 |
