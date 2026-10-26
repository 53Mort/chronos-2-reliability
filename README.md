# Chronos-2 时序预测与可靠性监测平台

> 本科毕业设计 · **v1.0 冻结基线**
> 用 Amazon Chronos-2（120M）做零样本多步预测，围绕「区间是否可信」做共形校准与双层漂移监测，并提供可复现实验流水线与可视化界面。

![管理台](docs/screenshots/dashboard.png)

![数据大屏](docs/screenshots/bigscreen.png)

## 核心结论

所有判定都来自**冻结测试段**（一次性解锁，之后不再据此调参）；假设与判定规则在结果产出前已预注册。

| 假设 | 判定 | 关键数据 |
|---|---|---|
| H1 原始 90% 区间覆盖不足 | **支持** | 82.42%，95% CI [81.11%, 83.70%]，3/3 组合 |
| H2 校准改善且代价受控 | **支持（2/3）** | h24 覆盖差距缩减 72.03%、宽度仅 +4.28%；h48 缩减 96.79%、宽度 +7.40%；metro 宽度 +29.83% 未过单组合门槛 |
| H3 L1 早于 L2 报警 | **不支持 / 不可检验** | 1/3 场景；原设计 stride=24 使「提前 12 步」等价于「早一个起点」 |
| H3'（事后新假设） | **支持（2/3）** | L1 中位 3.5h / 5.5h / 3.0h 检出；L2 中位 25h / 87h / 25h；参考期误报 4.99% |

其他结果：

- **相位错配（F1）**：校准段起点 11:00、测试段 15:00，4 小时相位差导致夜间 `q` 贴错位置。相位对齐校准 v2 把 h24 覆盖从 87.88% 提升到 **90.02%**，h11–h13 从 0.651/0.684/0.716 提升到 **0.880/0.895/0.880**。
- **模型对比**：household_h24 上 Chronos-2 MAE **0.3913**，优于 HistGradientBoosting（0.4382）与 Seasonal Naive（0.5314）；配对 moving-block bootstrap 95% CI 均不含 0。
- **可复现**：12 阶段流水线、53 个产物 SHA-256 清单、47 项测试全部通过。

## 功能

- **预测**：单变量小时级序列零样本多步预测，输出 P5/P50/P95，自动回填真实值并计算 MAE/RMSE/Pinball/覆盖率。
- **可靠性**：静态共形校准（逐 horizon 独立）、相位对齐校准 v2、在线拟合（只用校准段）、95% bootstrap 置信区间。
- **监测**：L1 输入层（window24/window6/ewma6/cusum 四变体）与 L2 回填误差层，合成漂移回放与漏报/误报统计。
- **可视化**：浅色管理台（9 页）+ 1920×1080 数据大屏（3D 数据流拓扑、3D 逐 horizon 柱阵、22 秒实验组合轮播）。

## 目录结构

```
backend/              FastAPI 服务：api/ 路由、services/ 预测·评估·校准·监测、db.py SQLite
frontend/             Vue 3 + TypeScript + Vite + ECharts + Three.js
scripts/              数据准备、W1–W7 实验脚本、run_all.py 一键流水线
experiments/configs/  冻结配置（primary.yaml、splits.json）
experiments/results/  主结果 CSV / JSON / Parquet 与 manifest（53 个产物）
tests/                47 项单元与集成测试
docs/                 数据字典、环境说明、用户手册、W7 回归记录
```

## 快速开始

环境：Windows 10/11、Python 3.11（项目内 `.venv`）、Node.js 18+；GPU 可选。

**Windows 一键启动**：首次装好依赖后，双击根目录的 `start.bat` 即可——它会检查环境与端口、启动前后端、等待服务就绪、注册内置样例并打开浏览器。若端口已被占用（例如上次的服务窗口没关），会提示先关闭旧窗口。以下是手动启动方式。

```powershell
# 1. 依赖
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 数据（原始数据不入库，需自行下载后放到 data/raw/）
#    UCI Household      -> data/raw/household_power_consumption.zip
#    UCI Metro Traffic  -> data/raw/metro_traffic.zip
.\.venv\Scripts\python.exe scripts\prepare_household.py
.\.venv\Scripts\python.exe scripts\build_splits.py
.\.venv\Scripts\python.exe scripts\prepare_metro.py     # 可选

# 3. 后端（端口 8000）
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 4. 前端（端口 5173）
cd frontend
npm install
npm run dev
```

- 管理台：<http://localhost:5173>
- 数据大屏：<http://localhost:5173/screen>（建议 1920×1080 全屏）
- 接口文档：<http://127.0.0.1:8000/docs>

数据来源与许可见 [LICENSE_NOTICES.md](LICENSE_NOTICES.md)；页面说明与 API 一览见 [docs/user_manual.md](docs/user_manual.md)。

## 复现实验

```powershell
.\.venv\Scripts\python.exe scripts\run_all.py --list     # 查看 12 个阶段
.\.venv\Scripts\python.exe scripts\run_all.py            # 按依赖顺序复现（跳过需 --allow-test 的测试段）
.\.venv\Scripts\python.exe scripts\run_all.py --verify   # 核对磁盘产物与清单 SHA-256 是否一致
```

`run_all.py` 会写出 `experiments/results/manifest.json` 与 `manifest.md`，记录环境版本、git 提交、冻结配置哈希、随机种子与全部产物哈希。

单元测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 结果与文档

| 文件 | 内容 |
|---|---|
| [experiments/results/main_results.csv](experiments/results/main_results.csv) | 冻结测试段模型主表 |
| [experiments/results/coverage_results.csv](experiments/results/coverage_results.csv) | 原始 vs 校准覆盖率与宽度 |
| [experiments/results/calibration_v2_comparison.csv](experiments/results/calibration_v2_comparison.csv) | 相位对齐校准 v2 四法消融 |
| [experiments/results/monitoring_v2_summary.csv](experiments/results/monitoring_v2_summary.csv) | 小时级 L1/L2 检出延迟 |
| [experiments/results/hypotheses_final.json](experiments/results/hypotheses_final.json) | H1/H2/H3 正式判定 |
| [experiments/results/failure_analysis.md](experiments/results/failure_analysis.md) | 失败与异常分析（F1–F4） |
| [experiments/results/manifest.md](experiments/results/manifest.md) | 可复现清单摘要 |

## 设计要点

- **不泄漏**：`backend/services/data.py` 的 `assert_usable()` 默认拒绝读取测试段；校准阈值只来自校准段，校准起点 `t + H` 必须早于测试段首个目标时刻。
- **预注册**：H1–H3 与判定规则在产出结果前冻结；H3' 为事后新假设，明确不替代 H3。
- **口径统一**：插值点仅用于保证输入时间轴连续，不参与任何指标计算与阈值估计。
- **降级可用**：WebGL 不可用时 3D 场景自动降级为 2D 节点列表，预测/校准/导出不受影响。

## 已知限制

1. metro 组合的校准宽度代价 +29.83%，说明静态共形校准对重尾、异方差数据代价偏高，后续可引入 CQR 或按尺度归一化的分数。
2. H3 因 stride=24 不可检验；H3' 是事后假设，只能作为探索性结论。
3. 当前只覆盖两个公开数据集、单变量单序列，未验证 Chronos-2 的多变量/协变量能力。
4. 监测为离线回放，不含在线调度与真实增量回填。
5. 系统为单用户本地部署，未包含鉴权与多租户。

## 许可与引用

- 第三方组件与数据许可详见 [LICENSE_NOTICES.md](LICENSE_NOTICES.md)（模型 Apache-2.0，数据集 CC BY 4.0）。
- 本项目调用 Chronos 与 conformal prediction 的既有方法，不宣称算法原创；论文引用时请列出对应文献。
- 本仓库代码仅用于毕业设计评审，未经许可请勿再分发。
