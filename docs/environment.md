# 环境与硬件实测记录（W0）

> 记录日期：2026-10-25　用途：固定环境、支撑复现与论文中的“运行成本”一节。
> 所有数值为本次真实运行结果，不是估计值。

## 1. 硬件

| 项 | 实测值 |
|---|---|
| CPU | AMD Ryzen 7 6800H（8 核 16 线程） |
| 内存 | 31.2 GB |
| GPU | NVIDIA GeForce RTX 3060 Laptop GPU，6144 MiB |
| 操作系统 | Windows（PowerShell 5） |

结论：**6GB 显存不是瓶颈**。Chronos-2（120M）在 context=1024、单序列推理时峰值显存仅 466.5 MB。

## 2. 软件

| 组件 | 版本 |
|---|---|
| Python | 3.11.9（`.venv` 虚拟环境） |
| PyTorch | 2.5.1+cu121 |
| transformers | 4.57.6 |
| chronos-forecasting | 2.3.2 |
| numpy | 2.4.6 |
| pandas | 3.1.0 |
| pyarrow | 26.0.0 |
| scikit-learn | 1.9.1（W2 加入，用于 HGB 强基线） |

完整依赖见根目录 `requirements.txt`（`pip freeze` 生成，共 53 项）。

**W2 依赖决策：** 未采用 `statsforecast` 的 AutoETS —— 它要求 `pandas<3.0`，会把已冻结的 pandas 3.1.0 降级到 2.3.3，破坏 W0/W1 已验证的环境。按方案既定规则改用 `HistGradientBoostingRegressor` 作为第二基线（详见 `experiments/configs/primary.yaml` 的 `baselines.strong_baseline`）。

## 3. 可复现安装步骤

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
# 1) 先装 CUDA 版 torch（默认 PyPI 源装的是 CPU 版）
.\.venv\Scripts\python.exe -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
# 2) 再装其余依赖
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**已验证的坑：** 直接 `pip install chronos-forecasting` 会拉到 `transformers 5.x`，而 transformers 5.x 要求 `torch>=2.6`，在本机 torch 2.5.1 上会报
`NameError: name 'nn' is not defined` 并静默禁用 PyTorch。必须把 `transformers` 锁在 `<5`（当前 4.57.6）。

## 4. 冒烟测试结果（`scripts/w0_smoke.py`）

配置：`amazon/chronos-2`，device=cuda，context_length=2048（W1 冻结值），prediction_length=24，quantile=[0.05, 0.5, 0.95]，单序列。

| 指标 | 数值 |
|---|---|
| 模型加载耗时（本地缓存已存在） | 2.34 s |
| 模型加载耗时（首次，含权重下载） | 30.45 s |
| 单序列推理耗时 | 0.287 s |
| 峰值显存 | 469.5 MB |
| 留出 24 步 MAE | 0.3831（目标均值 0.8312） |
| 90% 区间平均宽度 | 1.2591 |

> 注：只有 24 个测试点，覆盖率 **不构成任何统计结论**，仅用于确认“预测值—真实值—区间”三者能正确对齐并落盘。

产物：
- `experiments/results/w0_smoke_predictions.csv`（timestamp / y_true / y_pred / q05 / q95 / covered）
- `experiments/results/w0_smoke_report.json`

## 5. 数据实测（`scripts/prepare_household.py`）

| 项 | 实测值 |
|---|---|
| 原始压缩包 | 19.7 MB |
| 原始分钟级行数 | 2,075,259 |
| 时间范围 | 2006-12-16 17:24 ~ 2010-11-26 21:02 |
| 小时级行数 | **34,589** |
| 时间断档（缺失小时） | 0 |
| 目标列 `Global_active_power` 小时级缺失率 | 1.2171% |

产物：
- `data/interim/household_hourly.parquet`
- `data/interim/household_quality.json`（含来源、许可证、缺失率、分布摘要）

## 6. W1 基准结果与配置冻结（`scripts/w1_benchmark.py`）

测试口径：96 个预测起点，H=24，stride=24（不重叠），**所有配置共用同一组起点**；起点落在验证段内，上下文允许回溯到训练段（只用历史，无泄漏）；窗口无缺失，未做插值。评分指标为三个分位数（0.05/0.5/0.95）的平均 pinball loss。

context 敏感性（batch=32，cross_learning=False）：

| context | pinball | MAE | 90% 覆盖 | 平均宽度 | 96 起点耗时 | 峰值显存 |
|---:|---:|---:|---:|---:|---:|---:|
| 512 | 0.1462 | 0.5572 | 0.8368 | 2.1821 | 0.25 s | 508 MB |
| 1024 | 0.1426 | 0.5430 | 0.8164 | 2.1114 | 0.46 s | 548 MB |
| **2048** | **0.1378** | **0.5321** | 0.8320 | 2.0651 | 1.15 s | 627 MB |
| 4096 | 0.1378 | 0.5338 | 0.8685 | 2.0654 | 2.09 s | 786 MB |
| 8192 | 0.1378 | 0.5338 | 0.8598 | 2.0562 | 4.10 s | 1100 MB |

batch_size（16 / 32 / 64）在同一 context 下**精度完全相同**，只影响耗时与显存 —— 说明批量推理是安全的提速手段，不改变结果。

**冻结配置（写入后续 `primary.yaml`）：**

```yaml
model: amazon/chronos-2
context_length: 2048
batch_size: 32
cross_learning: false
device: cuda
quantiles: [0.05, 0.5, 0.95]
```

选择依据（在看测试集之前预先声明）：**以验证段 pinball 最小为主准则，打平时取成本最低者**。2048 与 4096/8192 的 pinball 相同（0.1378），但 2048 的 MAE 最低（0.5321）且耗时约为 4096 的一半、8192 的四分之一，因此 2048 为帕累托最优。**没有以“让 H1 更容易成立”为标准挑配置。**

吞吐结论：96 个起点 1.15 s ⇒ 288 个起点约 3.5 s。三个预注册组合的滚动评估总推理时间在秒级，**算力不构成项目风险**。

### 6.1 两个额外发现（影响后续设计）

1. **cross_learning=True（bs=100）**：覆盖率升到 0.9089（接近名义 90%），但 pinball 变差（0.1446）、MAE 变差（0.5611），且结果依赖批次构成，不可稳定复现。**不进入主配置**，只能作为次要探索结果。
2. **Chronos-Bolt-Tiny 无法输出 90% 区间**：它只在 0.1–0.9 分位数上训练，请求 0.05/0.95 会被钳制到 0.1/0.9 并给出警告。因此若启用 Plan B，名义覆盖水平必须改为 **80%**，否则与预注册的 90% 不可比。这条必须写进风险预案，不能直接替换模型了事。

## 7. W1 验收

- [x] 固定环境可成功完成预测，记录模型 ID / 版本 / 输入长度 / 预测长度 / 设备 / 耗时
- [x] 批量吞吐、context 敏感性、冷热启动均已实测
- [x] 模型与 context_length 已冻结，依据可追溯
- 产物：`experiments/results/w1_benchmark.csv`、`w1_benchmark_meta.json`、`w1_benchmark_bolt_reference.csv`（Bolt 效率参考，含分位数钳制问题）
