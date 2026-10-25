# Chronos 毕设系统优化版执行方案（V3.0）

> **版本日期：** 2026-10-24（按新增评审意见修订）  
> **方案定位：** 以完成可演示、可测试、可申请软件著作权的系统为第一目标；论文研究是附加收益，不作为交付前提。  
> **核心模型：** Chronos-2；默认本机推理，不依赖付费 API。  
> **优化依据：** 在 V2.0 基础上，吸收新增评审意见，核验有限样本 conformal 分位数、时间序列依赖下的统计不确定性、基线要求和预注册假设。用户提供的新增评审文字实际列出问题 1–4，未看到第 5 条；V3.0 按已提供的四条处理，并补充处理其未覆盖的多重比较和方法定义问题。  
> **重要边界：** 所有预期效果均作为待验证假设，不预设算法一定胜出。

---

## 0. 新增评审意见：采纳、修正与不直接照搬的部分

总体判断：**这次建议的主方向是对的，四项均值得认真采纳；但 H1/H2/H3 的阈值必须预先固定，不能在看过测试结果后调整。另外，不能把“至少一个组合显著”作为主要结论，也不能把普通 IID bootstrap 直接用于相关时间序列。**

| 新建议 | 判断 | V3.0 的处理方式 | 需要补充的限制 |
|---|---|---|---|
| 将 H1–H3 写成带判定阈值的可证伪假设 | **采纳并修正** | 预注册主数据、预测步长、名义覆盖水平和明确支持规则 | “至少一个数据集×步长”容易受多重比较影响；H1 改为唯一主配置，其他组合为预先列明的次要验证。 |
| 主表必须报告 95% CI，统计检验不能只写“时间允许” | **采纳** | 主结果采用时间块 bootstrap 95% 区间；模型差异使用配对 block bootstrap | 滚动预测误差存在序列依赖；不能按独立行进行普通 bootstrap。DM 检验可作为补充，不要求同时做两种检验。 |
| 必须有一个强于 Seasonal Naive 的传统基线 | **采纳** | Seasonal Naive + AutoETS 作为首选组合；若 AutoETS 在 W2 安装/调试受阻，则必须用 sklearn 的 HistGradientBoostingRegressor + 滞后/日历特征替代 | 不能再以“有时间再加”作为唯一替代方案；必须记录所用特征和多步预测方式。 |
| 明确静态校准的有限样本分位数、逐 horizon、n_cal 和 gap | **采纳** | 每个预测步长单独校准；使用有限样本修正阶数；报告 `n_cal`；校准与测试按时间隔离并设置 horizon purge | 在时间相关/漂移数据上不能把交换性条件下的理论覆盖保证直接宣称为真实保证。 |

### 0.1 本轮建议中还需要修正的两个统计细节

1. **H1 的“绝对覆盖差距 >5 个百分点”与只扩张区间的校准公式不完全匹配。** 若原始覆盖率高于 95%，只扩张区间只会进一步过覆盖。因此 V3.0 主线将非负分数校准明确定位为“补救 under-coverage（覆盖不足）”，将主假设写为主配置的原始覆盖率低于 85%；过覆盖则如实报告，不用只扩张的算法试图纠正。若未来需要同时校正过覆盖与覆盖不足，应实现并单独验证允许负修正量的标准 CQR 版本，而不是混用两种公式。
2. **L1 与 L2 的误报率不能简单预设谁一定更高。** 两者使用不同信号，若阈值不一致，直接比较误报率不公平。V3.0 要求先在无漂移验证段设定统一的误报预算（目标不超过 5% 的监测窗口），再比较检测延迟；实际误报率仍需报告。

这些判定阈值是项目的**预注册实验规则**，不是对实验结果的承诺。结果不符合标准时应写“未支持”，不得移动测试集、改阈值或挑另一个组合来改变结论。

---

## 1. 题目

### 推荐正式题目

**《基于 Chronos-2 的时间序列预测区间校准与可靠性监测系统设计与实现》**

如果校准模块在第 5 周前仍不稳定，采用更保守的备用题目：

**《基于 Chronos-2 的时间序列预测与可靠性监测系统设计与实现》**

产品名称可使用：**Chronos 时序预测与可靠性监测平台**。

不建议题目继续将“预警”作为唯一核心承诺。系统会包含“输入变化风险提示”，以及在真实值到达后进行的“预测性能退化确认”；它不声称能预知未来的预测误差。

---

## 2. 项目介绍

### 2.1 背景

时间序列预测被用于能源、交通、环境、设备运行和需求分析等领域。Chronos 将时间序列转成 token 并使用类似语言模型的方式预训练；Chronos-2 进一步支持零样本单变量、多变量和协变量预测，并能够输出多个分位数。毕设不需要从头训练基础模型，而是使用公开预训练权重构建可复现预测流程。

官方入口：
- [Chronos 官方 GitHub](https://github.com/amazon-science/chronos-forecasting)
- [Chronos-2 技术报告](https://arxiv.org/abs/2510.15821)
- [Chronos-2 模型卡](https://huggingface.co/amazon/chronos-2)
- [官方 Quickstart Notebook](https://github.com/amazon-science/chronos-forecasting/blob/main/notebooks/chronos-2-quickstart.ipynb)

### 2.2 痛点

1. 预测模型的误差会随序列、预测步长和数据时段变化，不能只展示单条预测曲线。
2. 原始模型输出的分位数区间不一定在目标数据上达到名义覆盖率，需要进行校准和实测。
3. 预测时刻还没有未来真实值，系统必须正确区分“尚未评估的预测”和“已完成评估的预测”。
4. 输入分布变化、预测区间失准和预测误差增大是相关但不相同的信号，不能混为同一种告警。
5. 很多 Demo 只显示图表，缺少数据质量检查、模型基线、实验历史、结果导出和复现能力。

### 2.3 系统要做什么

用户导入 CSV/Parquet 后，选择时间字段、目标字段、序列 ID（如有）、历史窗口、预测步长和名义覆盖水平。系统完成数据校验，调用本地 Chronos-2 输出预测中位数和分位数区间；再与朴素基线以及一个传统预测基线比较。校准模块可以根据独立校准窗口中的真实预测误差调整区间；可靠性监测模块分别记录输入风险和真实值到达后的性能退化。所有任务均保存输入范围、模型版本、配置、结果与指标，支持历史查询和 CSV 报告导出。

### 2.4 项目边界

**必须交付：**
- 数据集导入、字段映射和数据质量检查。
- 本地 Chronos-2 推理；若实际设备不适合，则用 Chronos-Bolt-Tiny 回退，并明确标明模型。
- Seasonal Naive + 一个传统第二基线（首选 AutoETS；如果 W2 仍受依赖或调试阻塞，必须切换到 HistGradientBoosting + lag/日历特征，不以只有 Seasonal Naive 作为最终对照）。
- 历史值、预测值、分位数区间和主评价指标。
- 静态区间校准或可复现的校准基线。
- L1 输入风险提示、L2 预测误差退化确认。
- 实验历史、任务详情、CSV 导出及说明文档。
- Three.js 总览页的轻量 3D 数据流可视化；其他业务分析保持可读的 2D 图表。

**可选增强：** ACI 在线校准、第二领域外部数据验证、可交互 3D 误差地形、动态选模、Docker 部署。

**本期不做：** 从零训练基础模型、LoRA 微调作为必需项、付费预测 API、Kubernetes、多用户复杂权限、把动态选模的性能提升作为交付前提。

---

## 3. 趋势依据（2023 → 2026）

| 年份 | 已公开的进展 | 对项目的启示 | 链接 |
|---|---|---|---|
| 2023 | TimeGPT-1 预印本推动预训练时间序列基础模型路线受到关注。 | 说明可探索“预训练模型 + 任务适配”，但不能仅靠调用模型声称创新。 | [TimeGPT-1](https://arxiv.org/abs/2310.03589) |
| 2024 | Chronos 公开论文与推理代码；其路线对时间序列进行缩放、量化/token 化并输出概率预测。 | 能以公开模型权重作为可运行基线。 | [Chronos 论文](https://arxiv.org/abs/2403.07815)、[官方仓库](https://github.com/amazon-science/chronos-forecasting) |
| 2024 | FEV 评估库公开，强调统一预测任务与评价。 | 系统应有固定的切分、指标和实验记录。 | [FEV GitHub](https://github.com/autogluon/fev)、[文档](https://autogluon.github.io/fev/latest/) |
| 2025 | Chronos-2 支持零样本单变量、多变量和协变量预测，并提供分位数预测。 | 能把预测区间校准和可靠性监测作为系统功能。 | [Chronos-2 报告](https://arxiv.org/abs/2510.15821)、[模型卡](https://huggingface.co/amazon/chronos-2) |
| 2025 | Proceed 研究概念漂移下的在线时间序列预测适应，并明确讨论预测窗口导致的真实值延迟问题。 | 预测记录和误差回填必须遵循因果时间顺序。 | [Proceed 论文](https://arxiv.org/abs/2412.08435)、[官方代码](https://github.com/SJTU-DMTai/OnlineTSF) |
| 2025 | ACI 与其他 conformal 方法进一步发展为时间序列非平稳环境下的区间校准研究。 | 校准是合理的增强方向，但需严谨说明覆盖保证的范围。 | [ACI](https://arxiv.org/abs/2106.00170)、[ECI ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/cab5ae2704d3e01f06a92512a5376b87-Abstract-Conference.html) |
| 2026 | Chronos 官方仓库仍在更新；截至本方案核验时，仓库 Releases 页面列出 v2.3.2。 | 固定版本、代码与依赖信息，避免滚动更新导致结果不可复现。 | [官方 Releases](https://github.com/amazon-science/chronos-forecasting/releases) |

**趋势结论：** 项目应从“调用预测模型”走向“预测区间、实测覆盖率、可靠性事件和实验可追溯”的完整流程。这里的趋势说明方向有技术依据，不代表本项目已拥有算法原创性。

---

## 4. 核心问题与研究假设

### 4.1 系统核心问题

1. 如何把原始时间序列整理为 Chronos-2 可消费的数据格式，并在本机完成可复现推理？
2. 原始分位数区间在选定数据上是否达到名义覆盖率？静态校准能否改善经验覆盖率与区间宽度的平衡？
3. 如何区分“输入分布变化提示”与“真实预测误差退化确认”？
4. 如何确保所有校准、阈值和模型选择只使用当时已经可见的数据？

### 4.2 预注册的可证伪假设（阈值在查看最终测试结果前冻结）

为避免“看完结果再挑最好看的组合”，V3.0 预先固定以下配置：

- **主数据集：** UCI Household Electric Power Consumption，重采样至小时级，目标列优先使用 `Global_active_power`。
- **跨域数据集：** UCI Metro Interstate Traffic Volume，小时级目标为 `traffic_volume`。
- **三个预注册的数据集×预测步长组合：** Household/H=24（唯一主配置）、Household/H=48、Metro Traffic/H=24。H 表示每次预测的未来步数；小时级数据中 24 步约为一天。
- **名义覆盖水平：** 90% 区间；原始区间由 Chronos-2 的 5% 和 95% 分位数构成。
- **测试集：** 在任何测试结果计算前固定起止时间、数据清理规则和指标；验证集只用于阈值选择和程序调试。

#### H1：主配置下存在可观察的原始区间覆盖不足

- **判定规则：** 在唯一主配置（Household、小时级、H=24）上，测试集原始 90% 区间经验覆盖率 `Coverage_raw < 85%`，即低于名义覆盖率至少 5 个百分点，则支持 H1；否则 H1 未获支持。
- **为什么不使用“至少一个数据集×步长”：** 在多个组合中只要挑到一个差距就算成功，会增加偶然命中的机会。其他组合只作为次要验证，全部报告，不替代主配置。

#### H2：静态区间扩张校准改善覆盖不足，且区间代价受控

- **适用前提：** 对预注册三个组合逐一检查；只有原始覆盖率低于 85% 的组合进入 H2 的“可评估组合”。如果少于两个组合符合前提，则报告“可评估组合不足，H2 不作总体判定”，不可临时换数据/步长凑数。
- **单组合成功条件：** 校准后绝对覆盖差距至少降低 50%，且该组合的平均区间宽度相对原始区间增加不超过 25%。覆盖差距定义为 `abs(Coverage - 0.90)`；相对宽度增幅定义为 `(Width_cal - Width_raw) / Width_raw`。
- **总体支持规则：** 至少 2 个预注册组合满足单组合成功条件；若 3 个组合均可评估，则至少 2/3 需成功。若只有 2 个组合可评估，则两者都需成功；若少于 2 个组合可评估，H2 不作总体判定。必须报告分母与所有组合结果。覆盖率改善但区间增宽超过 25%，不能算完全支持 H2。
- **限制：** 该规则是工程性、经验性成功标准，不是 conformal 理论保证；必须同时报告原始覆盖率、校准覆盖率、宽度和 95% CI。

#### H3：在受控漂移下，输入风险提示可能早于性能退化确认

- **实验场景：** 在单独的测试流中预先定义三种受控场景：均值上移、方差增大、均值与方差同时变化；注入时间、幅度和随机种子在运行实验前写入配置。无漂移验证片段用于阈值设定，不能用最终测试段反复调参。
- **阈值公平性：** L1 与 L2 的阈值分别只在无漂移验证段确定，目标误报预算为不超过 5% 的监测窗口；另行报告测试段实际误报率。
- **判定规则：** 在三种预先指定的漂移场景中，若至少 2/3 场景的 L1 检测延迟中位数比 L2 至少早 `H/2` 个采样步，则支持 H3；否则未获支持。每种场景须在不同注入起点重复运行，并报告各次结果，不只报告中位数。
- **定义：** L1 检测延迟是从注入点到输入风险提示的步数；L2 延迟是从注入点到系统依据已揭示真实值确认误差退化的步数。若某方法未触发，按预先设置的监测窗口结束时记为“未检测”，不可当成零延迟。
- **重要限制：** 不预设 L1 的误报率必然高于 L2；只在阈值校准方式透明的情况下比较二者。输入分布变化不必然导致预测失效，L2 也必然受真实值到达时间限制。

所有 H1–H3 均允许被实验否定。系统交付不依赖它们成功；如果假设未获支持，仍交付原始区间、校准对比、监测记录和可靠性看板，并如实写出边界条件。
---

## 5. 创新点 × 3（按真实贡献类型表述）

### 创新点 1：可追溯的预测—真实值回填生命周期

- **类型：系统工程 / 评估机制。**
- 每次预测都保存时间起点、输入窗口、模型版本、预测步长、分位数输出、运行耗时与配置。真实值到达后，才将真实值与对应预测关联并计算误差。
- **为什么不是套壳：** 自己实现了有因果时间顺序的任务生命周期、延迟真实值回填、历史复现和防泄漏校验，而不只是把模型推理接口包进网页。
- **验收：** 预测步长 H 的真实值未到达前，不显示该预测的最终误差，也不允许其参与校准或模型选择。

### 创新点 2：区间校准与双层可靠性监测

- **类型：预测可靠性增强 / 监测方法整合。**
- L1：检测近期输入统计特征变化，显示“输入分布风险提示”。
- L2：仅在真实值到达并完成评估后，依据滚动残差或覆盖失败记录“预测性能退化确认”。
- 通过原始分位数、静态 conformal 校准区间（可选 ACI）对比经验覆盖率和平均区间宽度。
- **为什么不是套壳：** 输出不只是预测曲线，而是提供校准前后可对比的区间、可追溯监测信号及其触发原因；模块由真实实验数据驱动。
- **验收：** 原始区间与校准区间均能计算覆盖率和平均宽度；L1/L2 事件类型和时间定义不同；页面不把 L1 风险提示误称为已确认预测失败。

### 创新点 3：多维实验可视化与可复现对比工作流

- **类型：系统交互 / 可解释实验管理。**
- 以同一组数据切分、预测起点和指标对比 Chronos-2、Seasonal Naive 与一个传统基线。用户可查看每次实验配置、分 horizon 指标、推理耗时和失败案例。
- **为什么不是套壳：** 系统能够重跑同一实验、查询原始结果并导出完整配置与指标；3D 大屏只是入口，实际评价仍由数据和模型输出决定。
- **验收：** 相同实验配置可再次运行并生成结构一致的结果；图表和表格数据来自后端结果而非静态写死。

**诚实说明：** 第 1、3 项主要是工程特色，第 2 项是把既有校准思想接入 Chronos-2 的实验性实现。不能把这些内容宣传为首创的 conformal 算法。项目的实际质量由系统完成度、评测严谨性和真实结果决定。

---

## 6. 系统架构（模块、数据流、模型选型与运行位置）

### 6.1 技术方案

| 层 | 选型 | 运行位置 | 说明 |
|---|---|---|---|
| 前端框架 | Vue 3 + TypeScript + Vite | 本机浏览器 | 页面、表单、结果表格和路由 |
| 2D 图表 | Apache ECharts | 浏览器本地 | 预测曲线、分位数区间、误差曲线和指标比较 |
| 3D 可视化 | Three.js | 浏览器本地 | 仅负责总览页一个轻量 3D 数据流/模型节点场景；可选误差地形 |
| 后端 API | FastAPI + Pydantic | 本机 | 数据上传、任务管理、运行状态、结果查询 |
| 数据处理 | pandas + NumPy | 本机 | 时间戳、缺失、重复项、聚合和字段映射 |
| 主模型 | `amazon/chronos-2` | 本机 CPU/GPU；慢时可短租云 GPU 做实验 | 默认不调用外部预测 API |
| 回退模型 | `amazon/chronos-bolt-tiny` | 本机 CPU/GPU | 仅在 W1 实测发现 Chronos-2 不适合设备时使用；结果须明确标名 |
| 基线 | Seasonal Naive + AutoETS；Plan B 为 HistGradientBoosting | 本机 | 其中至少一个非朴素传统基线是必做项，W2 结束前决定实现路径 |
| 校准 | 静态区间校准；可选 ACI | 本机 | 不需要训练 Chronos-2；所有校准量只从校准/验证段估计 |
| 数据库 | SQLite | 本机 | 单人毕设足够，减少运维成本 |
| 导出 | CSV；报告为可选 | 本机 | 用户可下载预测、指标和事件记录 |
| API 调用 | 无付费 API 依赖 | 不需要 | 本项目不使用外部大模型 API 处理预测 |

Chronos-2 官方模型卡和 README：
- [模型卡](https://huggingface.co/amazon/chronos-2)
- [官方 README](https://github.com/amazon-science/chronos-forecasting/blob/main/README.md)
- [官方 Quickstart](https://github.com/amazon-science/chronos-forecasting/blob/main/notebooks/chronos-2-quickstart.ipynb)
- [仓库 Releases](https://github.com/amazon-science/chronos-forecasting/releases)

### 6.2 逻辑数据流

```text
CSV / Parquet
    ↓
字段映射 + 数据质量检查
    ↓
按时间切分：训练/验证/校准/测试
    ↓
Chronos-2 推理 ───────── Seasonal Naive / AutoETS
    ↓                          ↓
原始预测分位数 + 推理耗时 + baseline 结果
    ↓
校准窗口估计区间修正量（只在训练/校准阶段）
    ↓
生成校准区间 + 经验覆盖率 / 区间宽度评估
    ↓
保存预测记录；真实值到达后回填并计算误差
    ↓
L1 输入风险提示 + L2 预测性能退化确认
    ↓
ECharts 业务图表 + Three.js 总览大屏 + 历史记录/CSV 导出
```

### 6.3 Three.js 可视化边界（结合你的前端需求）

**必须范围：** 系统总览页采用 3D 数据流/组件拓扑场景，将“数据集 → 预处理 → Chronos 推理 → 校准/评估 → 监测”表示为节点；节点状态来自真实后端任务状态。点击节点展示任务数量、耗时、最近错误和相关记录。

**可选范围：** 漂移监测页增加一个小规模 3D 误差地形（x=时间，y=序列或预测步长，z=误差）；只有在 ECharts 2D 指标已完成、剩余时间充足时再做。

**不建议：** 用 3D 替代预测曲线、模型指标表或分位数区间；这些应保留 2D 精确图表。避免为动画而生成大量无意义的数据点。应提供 2D 降级模式，并在真实设备上测试帧率。

参考：
- [Three.js 官方文档](https://threejs.org/docs/)
- [Three.js 官方示例](https://threejs.org/examples/)
- [Apache ECharts 官方文档](https://echarts.apache.org/)
- [Three.js WebGLRenderer](https://threejs.org/docs/#api/en/renderers/WebGLRenderer)

### 6.4 建议页面

1. **系统总览：** 3D 数据流场景 + 数据集数、预测任务数、最近任务、当前模型状态和待处理事件。
2. **数据集管理：** 文件导入、字段映射、采样频率、缺失值/重复时间戳检查、预览曲线。
3. **预测分析：** 历史值、Chronos-2 预测中位数、原始/校准区间、可选基线曲线和导出表。
4. **区间可靠性/模型对比：** 原始与校准区间覆盖率、平均宽度、MAE/RMSE/Pinball/WQL、推理耗时和分 horizon 结果。
5. **漂移监测：** L1 输入风险、L2 性能退化、事件时间线、变更前后数据和误差走势；3D 误差地形仅作可选增强。
6. **实验记录：** 配置、模型版本、数据切分、指标、日志和结果下载。

### 6.5 最小可行接口清单

- `POST /api/datasets`：上传数据集及字段映射。
- `GET /api/datasets`：数据集列表与状态。
- `POST /api/forecasts`：提交预测任务。
- `GET /api/forecasts/{id}`：任务状态、预测结果和元数据。
- `POST /api/evaluations`：运行固定配置的滚动评估。
- `GET /api/experiments`：历史实验列表与指标。
- `GET /api/monitoring/events`：L1/L2 事件记录。
- `GET /api/exports/{id}`：下载结果 CSV。

接口名可在开发过程中调整；第 4 周只要求数据上传、预测、结果查询和图表显示跑通。

---

## 7. 数据与评测

### 7.1 数据源

| 数据集 | 真实公开资料 | 用途 | 使用策略 |
|---|---|---|---|
| UCI Individual Household Electric Power Consumption | [UCI 数据集页](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption) | 主数据集：时间序列预处理、预测、区间校准与监测 | 官方页面记录 2,075,259 条、9 个字段、分钟采样、约 1.25% 行有测量值缺失，CC BY 4.0。先重采样为小时级或 15 分钟级；先取连续子区间跑通全流程，最终评估规模根据算力和截止时间决定。 |
| UCI Metro Interstate Traffic Volume | [UCI 数据集页](https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume) | 可选跨领域外部验证：交通流量 | 官方页面记录 48,204 条、小时级数据、9 个字段（含目标字段），2012–2018 年，CC BY 4.0，无缺失。可先选连续 2,000 条左右做快速验证；若进度允许再扩大。 |
| FEV 基准生态 | [FEV GitHub](https://github.com/autogluon/fev)、[文档](https://autogluon.github.io/fev/latest/) | 可选扩展 | FEV 是评估库，不是单一数据集；具体数据任务的许可、获取方式、是否需要额外下载必须逐个核查，不能笼统地把所有 FEV 任务视为同一种许可。 |
| ETT 数据 | [ETDataset GitHub](https://github.com/zhouhaoyi/ETDataset) | 可选传统基准 | 使用和再分发前检查仓库当前 LICENSE；不作为第一优先数据源。 |

**关于“2000 条限制”：** DeepSeek 评审文件将“数据公开或自建 ≤2000 条”写为约束，但这不是你在最初需求中明确确认的限制。V2.0 因此将约 2,000 个连续点作为快速试跑和演示子集，而不是无条件规定所有评估数据最多只能有 2,000 行。如果学校或导师确实要求严格上限，正式主实验也必须遵守并在文档中说明样本局限。

**注意协变量：** 交通数据中的天气值只有在预测发布时已经真实可得，才能用作未来协变量。若未来天气不可用，主比较就用历史 `traffic_volume` 与可知的日历特征；不得输入未来真实天气数据制造信息泄漏。

### 7.2 数据切分、预注册与防泄漏

#### 预注册主实验

- 主数据：Household 小时级、H=24。次要组合：Household H=48、Metro Traffic H=24。
- 名义区间：90%；`Coverage = mean(y_t ∈ [lower_t, upper_t])`；覆盖差距为 `abs(Coverage - 0.90)`。
- 主比较：Chronos-2 原始区间 vs 非负分数静态校准区间；模型预测精度比较为 Chronos-2 vs Seasonal Naive vs 一个传统强基线。
- 主要统计输出：每个预注册组合的指标点估计、95% block-bootstrap CI，以及配对差异的 95% CI。
- 冻结之后不因结果不理想而修改数据范围、预测步长、指标定义或判定阈值。

#### 时间分段

建议先按时间顺序分为：约 50% 历史/基线段、15% 验证段、15% 校准段、20% 测试段。比例可因数据边界略调，但必须在首轮主实验前写进 `experiments/configs/primary.yaml` 并冻结。

- 基线模型拟合、缺失值处理参数和阈值选择不得读取测试标签。
- Chronos-2 是预训练零样本模型，不等于可以使用未来信息；它每次预测仍只能接收预测发布时已知的上下文及协变量。
- 校准预测起点必须满足：用于计算校准分数的所有真实目标值都在测试开始之前已经到达。
- **Purge gap：** 在校准预测起点与测试预测起点之间，至少按最大预测步长 H 做隔离；更严格的判断是校准分数对应的目标时间戳必须全部早于第一个测试目标时间戳。保存实际的分段边界和目标时间戳，以便测试代码检查。
- 对多步预测，主线逐 horizon（每个预测步长 h）单独评估、单独校准，不将不同 horizon 的分数池化后只报告一个数字。
- 对缺失值、重采样、异常行的处理规则只由训练/验证段确定，原始文件保留不覆盖；所有操作写入预处理日志。
- 真实值没有到达时，预测记录的 `actual_value` 和 `error` 应为空；到达后才能补齐，不得在历史回放中提前使用未来标签。

#### 强制统计不确定性分析

- 对测试时序按时间块进行 moving-block bootstrap，保留块内局部相关性；不允许把每个时间点当作独立样本来做普通 IID bootstrap。
- 主表的覆盖率、平均区间宽度、MAE/RMSE 与模型差异均报告 95% 区间。模型比较采用**配对**块重采样：每次对同一时间块同时抽取 Chronos-2 与基线对应的误差，估计差值的 95% CI。
- 默认至少 1,000 次 bootstrap 重采样；块长度初始取主预测步长 H，并对 `H/2` 与 `2H` 做敏感性检查。块长选择和敏感性结果写入实验协议。该方法是依赖结构下的近似不确定性估计，不是无条件的有限样本保证。
- Diebold–Mariano（DM）检验可作为额外验证，尤其需为多步重叠预测的损失差处理序列相关；**不是必须同时做 DM 和 bootstrap**，本项目以配对 block bootstrap 为必做主方法。参考：[Diebold & Mariano, Comparing Predictive Accuracy](https://www.tandfonline.com/doi/abs/10.1080/07350015.1995.10524599)、[Block bootstrap 技术说明](https://scores.readthedocs.io/en/stable/tutorials/Block_Bootstrapping.html)。
- 若数据含多个序列，既报告整体汇总，也报告逐序列/序列分组结果；不要只用一个平均值掩盖失败序列。
- 预先固定主比较，其他数据集×horizon 组合属于次要/探索性结果。若多个次要检验同时作显著性判断，应说明多重比较处理；不把每个次要组合都包装成独立确认性结论。

### 7.3 校准方法的可复现定义

#### A. 原始区间（基线）

- 名义 90% 区间取 Chronos-2 对应 horizon 的 5% 与 95% 分位数：`[L_{i,h}, U_{i,h}]`。
- 报告经验覆盖率、绝对覆盖差距、平均区间宽度和 Pinball loss/WQL（选定一种概率预测损失作为主指标）。

#### B. 静态非负分数 conformal 风格区间扩张（必须完成）

本项目第一版明确采用**只扩张、不收缩**的简单校准变体，目标是修复覆盖不足；不把它称为完整在线校准算法。

对每个校准预测起点 `i` 和每个 horizon `h`，等真实值 `y_{i,h}` 到达后计算：

` s_{i,h} = max(L_{i,h} - y_{i,h}, y_{i,h} - U_{i,h}, 0) `

每个 horizon 单独收集 `n_cal,h` 个校准分数并升序排序为 `s_(1,h) ≤ … ≤ s_(n,h),h`。对于 `alpha=0.10`，使用有限样本修正阶数：

` k_h = ceil((n_cal,h + 1) * (1 - alpha)) `

若 `k_h ≤ n_cal,h`，取 `q_h = s_(k_h,h)`；若 `k_h > n_cal,h`，则有限样本规则对应的阈值无法由有限的校准分数给出，系统标记“校准样本不足”，不伪造有限阈值。校准区间为：

`[L_cal, U_cal] = [L - q_h, U + q_h]`

这是非负分数变体，因此 `q_h ≥ 0`，只会扩张区间。**它适合评价覆盖不足的缓解，不适合修正原始过覆盖。** 如果原始覆盖率高于名义值，系统报告过覆盖，不以继续扩张来伪装改善。

#### 校准样本量与时间 gap

- 数学上的有限修正条件为 `k_h ≤ n_cal,h`；90% 区间至少需 9 个分数才存在有限的 order statistic，但这只是数学下限，不代表实际校准稳定。
- **工程最低门槛：每个 horizon 至少 100 个已评分校准预测起点**；该阈值是本项目的操作规则，不是理论保证。少于 100 个时，页面标记“校准样本偏少/估计不稳定”，仍显示样本量，但不将覆盖率结果当作可靠的确认性结论。
- 逐 horizon 校准；不要将 h=1 与 h=24/48 的分数混合。
- 校准区间和最终测试区间严格按时间分离。最后一个校准预测的目标时间戳必须早于测试目标区间；对最大步长 H 保留 purge gap，并通过 `test_no_future_leakage.py` 自动验证。
- 时间序列存在自相关，因此即使 `n_cal,h ≥ 100`，也不自动满足交换性；报告中明确传统 split conformal 的有限样本覆盖结论依赖交换性，时序数据和漂移条件下的覆盖结果主要按经验结果解释。

#### C. ACI（可选增强）

只有 B 已稳定、主实验和 8 周排期未受影响时才实现。ACI 必须只在真实结果到达后更新，并明确引用其长期覆盖频率的理论范围；不声称保证每一段时间、每条序列上的条件覆盖。

**不纳入主线：** 时间衰减加权 conformal。没有充分完成假设和文献验证前，不把“近期样本权重更高”表述为严格具有分布无关保证的方法。

方法参考：
- [Conformalized Quantile Regression](https://arxiv.org/abs/1905.03222)
- [Adaptive Conformal Inference Under Distribution Shift](https://proceedings.neurips.cc/paper_files/paper/2021/hash/0d441de75945e5acbc865406fc9a2559-Abstract.html)
- [Error-quantified Conformal Inference for Time Series, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/cab5ae2704d3e01f06a92512a5376b87-Abstract-Conference.html)

### 7.4 模型基线（强制至少两条基线）

1. **Seasonal Naive（必须）**：按预设季节周期复制上一季节值；周期与采样频率匹配，并在验证段固定。
2. **AutoETS（首选强基线，必须选用一个强于朴素基线的传统模型）**：优先使用 [StatsForecast](https://github.com/Nixtla/statsforecast) 的 AutoETS；与 Chronos-2 使用相同目标序列、预测起点、horizon 和可用历史信息。
3. **强基线 Plan B：HistGradientBoostingRegressor（必须的备用项）**：若 W2 结束前 AutoETS 依赖/调试不稳定，改用 scikit-learn 的 `HistGradientBoostingRegressor`，基于严格过去的 lag 特征和可知日历特征预测；记录递归或 direct multi-step 的实现方式。不得因为 AutoETS 失败退回到只比较 Seasonal Naive。
4. **Chronos-2（主模型）**：固定官方模型版本、`context_length`、`batch_size`、分位数和运行设备。
5. **Chronos-Bolt-Tiny（可选回退/效率对照）**：只有主模型本机运行无法按期满足时才作为回退模型或效率对照；所有界面与报告必须使用真实模型名。

**公平比较要求：** 同一数据切分、预测起点、目标变量、horizon 和可用信息。若某个模型没有原生概率区间，不人为把点预测包装成 Chronos 区间；点预测精度与区间可靠性分别比较。

链接：
- [StatsForecast 官方 GitHub](https://github.com/Nixtla/statsforecast)
- [scikit-learn HistGradientBoostingRegressor 文档](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html)
- [Chronos 官方 GitHub](https://github.com/amazon-science/chronos-forecasting)

### 7.5 指标与统计报告（主结果强制 95% CI）

| 维度 | 主指标 | 次指标 | 强制报告 |
|---|---|---|---|
| 点预测精度 | MAE、RMSE | MASE（缩放分母按训练段计算） | 每个预注册数据集×horizon 的点估计和 95% block-bootstrap CI |
| 区间可靠性 | 名义 90% 区间经验覆盖率、绝对覆盖差距、平均宽度 | 漂移前后覆盖率、按 horizon/序列覆盖率 | 原始与校准同时报告，给出覆盖率差和宽度差的 95% CI |
| 概率预测 | Pinball loss 或 WQL（二者择一为主指标，注明定义） | 其他分位数损失 | 不能只报覆盖率，因为过宽区间也可能覆盖好 |
| L1 输入变化提示 | 检测延迟、无漂移验证段触发率/测试段误报 | 输入统计量曲线 | 合成漂移点和阈值预先固定 |
| L2 性能退化确认 | 从注入点/真实误差升高到确认事件的延迟、漏报/误报 | 滚动 MAE/EWMA | 只能在真实值到达后确认，不能声称预测未来误差 |
| 预测器比较 | `MAE(Chronos-2) - MAE(baseline)` 等配对差值 | 分 horizon、逐序列结果 | 配对 block-bootstrap 95% CI；不要只看模型各自 CI 是否重叠 |
| 运行成本 | 单次预测耗时、内存/显存、任务成功率 | 3D 页面帧率 | 在实际硬件环境记录，不宣称跨设备普遍性能 |

**统计协议必须执行：**

1. 至少 1,000 次 moving-block bootstrap 重采样；主报告采用 95% CI。
2. 模型对比采用配对块重采样，确保每次抽到的是相同时间段下两个模型的配对损失。
3. 主预测步长为 H，默认块长先取 H；对 H/2 与 2H 做块长敏感性检查。该选择属于分析方案，需在实验报告注明，并不提供无条件精确保证。
4. 主配置只有一个；其余组合按预注册顺序报告为次要结果。不要在多个组合里挑最有利的一组取代主结果。若对多个次要比较作推断，说明多重比较策略或明确标为探索性结果。
5. DM 检验可在额外时间做为敏感性分析，但不是 bootstrap 的替代借口，也不要求两种方法都实现。对于重叠多步预测，DM 需正确处理损失差序列相关。

### 7.6 最低实验矩阵

- **固定组合：** Household/H=24（主配置）、Household/H=48、Metro Traffic/H=24。
- **方法：** Chronos-2 原始区间、静态非负分数校准区间；ACI 只作增强。
- **点预测基线：** Chronos-2、Seasonal Naive、AutoETS 或其明确的 HistGradientBoosting 备用项。
- **合成变化：** 无漂移验证段 + 测试段中预先注入均值变化与方差变化；注入点/强度/种子提前写入 config。最初不加入复杂的多种漂移，以控制范围。
- **主指标：** MAE、RMSE、90% 覆盖率、覆盖差距、平均区间宽度、配对差值 95% CI。
- **次指标：** Pinball/WQL、L1/L2 检测延迟、误报/漏报、推理耗时、资源占用。
- **失败结果：** 若原始区间没有明显覆盖不足，则 H1 不支持；如果可评估组合不足，H2 标注不可判定；系统仍需完成校准对比页面和原始结果展示。

---

## 8. 算力与预算

### 8.1 算力策略

- 不训练 Chronos-2；不做 LoRA 作为本期任务。
- W1 在真实开发设备测试模型加载、预测耗时、内存/显存。120M 参数本身不等于某一台机器一定能稳定运行，实际开销受数据长度、批量和依赖影响。
- 无可用 NVIDIA GPU 时先在 CPU 上跑最小样例；速度不够再试 Chronos-Bolt-Tiny 或短时云 GPU。
- 3D 大屏中的 WebGL 场景由浏览器 GPU 负责，不与 Python 模型 GPU 需求混为一谈；测试机需同时能运行浏览器 WebGL 与本地模型推理。

### 8.2 预算（人民币、规划范围而非实时报价）

| 项目 | 本期策略 | 预算估算 | 说明 |
|---|---|---:|---|
| Chronos 模型训练 | 不训练 | ¥0 | 使用官方预训练权重。 |
| 本地推理 | 使用现有设备 | 新增费用约 ¥0 | 不含已有设备购置成本与电费。 |
| 可选云 GPU | 仅当本机推理明显影响实验进度时租用 | 预留 ¥100–600 | 实际按供应商、地区和实例实时价格核算，不把预算假设当成报价。 |
| 付费预测 API | 不用 | ¥0 | 不让系统依赖外部 API。 |
| 存储 | 原始数据、实验结果保存在本地；按许可不随软件打包全部数据 | 新增费用约 ¥0–100 | 若需要云盘另行查价。 |
| 数据可视化 | Vue / ECharts / Three.js 开源库 | 软件授权费用通常可为 ¥0 | 仍要保留依赖及许可证清单。 |
| **总预算** | 本地优先，云 GPU 可选 | **目标 ¥0–700，预留上限 ¥1,000** | 数字为项目预算规划，不是供应商实时报价，也不含电脑购置成本。 |

价格参考（下单前需重新核价）：[AWS EC2 On-Demand Pricing](https://aws.amazon.com/ec2/pricing/on-demand/)、[AWS G5 实例说明](https://aws.amazon.com/ec2/instance-types/g5/)。默认不调用云 API，不进行大模型训练。

---

## 9. 8 周计划（目标 / 产出 / 验收 / 卡点预案）

> 计划按单人、8 周、以本地开发为主来设计。DeepSeek 评审里提到的“≤30 小时/周、RTX 3060 Laptop 6GB、预算 2000 元”等仅作保守规划假设，需在 W1 根据真实设备验证。

### W1：官方模型跑通与硬件试测

- **目标：** 安装官方 Chronos 包，运行 Quickstart，测量目标机器上的加载时间、推理时间和 RAM/VRAM，并固定预注册实验所需的模型/库版本。
- **产出物：** `environment.md`、依赖锁定文件、最小预测脚本、预测 CSV、硬件测试记录。
- **验收标准：** 从固定环境可以成功完成一次预测；记录模型 ID、版本、输入长度、预测长度、设备和耗时。
- **卡点预案：** Chronos-2 无法加载/太慢时先用最小数据和更小 batch 排错；再考虑官方 Chronos-Bolt-Tiny。CPU 和显存能否满足需求以实测为准，不预先保证。

### W2：数据处理与强基线（第二基线必须落实）

- **目标：** 导入 Household 子集并完成字段、时间戳、缺失值、频率检查；实现 Seasonal Naive 和 AutoETS。若 AutoETS 在 W2 截止仍不能稳定运行，立即切换 HistGradientBoosting + 过去 lag/日历特征，不再延后决策。
- **产出物：** 数据字典、预处理脚本、数据质量报告、`baseline_comparison.csv`、固定主配置草案。
- **验收标准：** 两个基线都可在同一时间切分上得到 MAE/RMSE；Chronos-2 也在相同数据范围完成初始预测；记录基线参数和特征工程规则。
- **卡点预案：** AutoETS 依赖/周期设定问题超过半天仍未排除，切换 HistGradientBoosting；不得退回到仅 Seasonal Naive。

### W3：滚动评估、校准分段与必做统计

- **目标：** 固定训练/历史、验证、校准、测试时段；实现逐 horizon 的指标、校准分数及配对 moving-block bootstrap。
- **产出物：** `primary.yaml`、`evaluation_service`、预测/真实值回填记录、覆盖率/区间宽度计算、95% CI 脚本、分段时间戳和 purge-gap 报告。
- **验收标准：** H=24 为唯一主配置；预注册次要组合固定；每个主指标能输出点估计和 95% block-bootstrap CI；未到达真实值不能用于误差或校准；同一配置可重跑。
- **卡点预案：** 完整滚动评估过慢时减少预测起点数量，但保留时间顺序、预先固定的测试段和 bootstrap 主流程；先减少次要组合，不取消主结果 95% CI。

### W4：最小 Web Demo（必须有）

- **目标：** 完成数据选择/上传、预测任务、结果展示、实验历史的最小闭环。
- **产出物：** 可运行前后端、ECharts 预测曲线、数据库表和 API 说明；Three.js 只完成一个简单静态/动态数据流场景原型。
- **验收标准：** 浏览器可选择样例数据、运行预测、看到真实值/预测值/区间、查看指标及历史任务；3D 场景可加载但不影响核心功能。
- **卡点预案：** Vue/Three.js 进度拖延时，先确保 2D 页面和 API 可用；3D 回退到简单节点图，不可因材质、光效或动画阻塞 Demo。

### W5：静态校准、双层监测与预注册假设检查

- **目标：** 完成按 horizon 独立的静态区间校准、输入风险 L1、性能退化确认 L2；按预注册规则计算 H1/H2/H3 是否得到支持。
- **产出物：** 校准服务、`n_cal` 和分位数阶数日志、覆盖率/宽度 95% CI、合成均值/方差变化回放、L1/L2 事件表。
- **验收标准：** 每个 horizon 单独校准；`k=ceil((n_cal+1)(1-alpha))` 的有限样本修正规则有单元测试；每 horizon 低于 100 个已评分校准起点时显示“样本偏少”；L1/L2 用验证段定阈值并报告检测延迟、误报。
- **卡点预案：** ACI 不作为本周要求；如果静态校准区间没有改善，保留原始/校准对比和失败结果，不移动测试切分、不硬凑覆盖率。

### W6：主实验、置信区间、消融与软著资料起草

- **目标：** 在冻结测试段跑完三个预注册组合；完成模型主表、校准表、95% CI、必要的消融和失败分析，开始软著材料整理。
- **产出物：** `main_results.csv`、`coverage_results.csv`、`bootstrap_ci.csv`、`failure_analysis.md`、许可证清单、用户手册草稿。
- **验收标准：** Seasonal Naive 和 AutoETS/备用强基线都已比较；H1/H2/H3 按固定规则标记支持/未支持/不可判定；主结果有 95% CI；逐 horizon 结果可追溯到预测文件和 config。
- **卡点预案：** 若 Metro Traffic 未完成，只保留 Household 两个预注册结果并把跨域验证标为缺失，不拿主配置的测试结果调参。若 W6 尚未完成统计脚本，优先实现 paired block bootstrap，再做其他增强。

### W7：外部数据验证、3D 总览与回归测试

- **目标：** 如 Metro Traffic 仍未完成则本周完成最小外部验证；完成 Three.js 总览页和回归测试。
- **产出物：** 跨域结果（若数据处理完成）、可交互 3D 总览、WebGL 关闭时的 2D 降级模式、测试记录。
- **验收标准：** 3D 节点状态来自后端，不是只播放动画；预测曲线和模型结果继续由 ECharts 显示；核心流程在无 3D 时仍能完成。
- **卡点预案：** 优先保留数据导入、预测、校准、指标和历史记录；移除复杂 3D 地形，保留简单节点场景。不得为优化 3D 光效而牺牲主实验和系统稳定性。

### W8：版本冻结、文件整理与答辩 Demo

- **目标：** 冻结 v1.0；完成安装说明、系统设计、实验协议、测试报告、数据来源/许可证说明、软著准备材料和演示脚本。
- **产出物：** `v1.0` 标签、README、依赖锁定、用户手册、软著材料草稿、实验结果 CSV、答辩演示录屏/流程。
- **验收标准：** 在干净环境按文档运行；完成“导入数据 → 预测 → 原始/校准区间 → 模型基线比较 → L1/L2 监测 → 历史结果 → CSV 导出”；主表具备 95% CI；H1–H3 结论与实际结果一致。
- **卡点预案：** W8 禁止新增算法/页面。停掉不稳定的 ACI、三维误差地形或其他增强，保证可运行系统、结果和说明文档完整。

### 每周必须坚持

- 每周至少保留一个可运行版本与代码提交。
- 算法先以独立脚本验证，再封装 API，再接入前端。
- 保存配置和真实实验输出，不只保存截图。
- 主数据、主 horizon、阈值和判定规则在看测试结果前冻结。
- W4 必须有可演示 Demo；W6 开始整理软著文档；W8 冻结功能。

---

## 10. 交付物与代码仓库结构

### 10.1 仓库结构

```text
chronos-reliability-system/
├── README.md
├── LICENSE_NOTICES.md
├── requirements.txt
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── views/
│       │   ├── Overview3D.vue
│       │   ├── DatasetManager.vue
│       │   ├── ForecastAnalysis.vue
│       │   ├── IntervalReliability.vue
│       │   ├── DriftMonitoring.vue
│       │   └── ExperimentHistory.vue
│       ├── components/
│       │   ├── TimeSeriesChart.vue
│       │   ├── MetricCards.vue
│       │   └── DataFlowScene.ts
│       └── api/
├── backend/
│   ├── main.py
│   ├── api/
│   │   ├── datasets.py
│   │   ├── forecasts.py
│   │   ├── evaluations.py
│   │   └── monitoring.py
│   ├── services/
│   │   ├── data_validation.py
│   │   ├── preprocessing.py
│   │   ├── chronos_service.py
│   │   ├── baseline_service.py
│   │   ├── interval_calibration.py
│   │   ├── evaluation_service.py
│   │   └── reliability_monitor.py
│   ├── db/
│   └── schemas/
├── experiments/
│   ├── configs/
│   ├── baseline_runs/
│   ├── calibration/
│   ├── synthetic_shift/
│   └── results/
├── data/
│   ├── README.md
│   └── sample/
├── tests/
│   ├── test_data_validation.py
│   ├── test_time_split.py
│   ├── test_no_future_leakage.py
│   ├── test_calibration.py
│   └── test_api.py
└── docs/
    ├── system_design.md
    ├── database_design.md
    ├── experiment_protocol.md
    ├── installation.md
    ├── user_manual.md
    └── test_report.md
```

该结构是目标结构，不要求第一周创建完所有目录。不要把 Chronos 官方整个仓库复制进项目仓库，也不要提交模型权重和许可不允许再分发的数据。

### 10.2 最低可交付 Demo

- 打开本地 Web 系统。
- 选择或导入一个公开时间序列子集。
- 检查时间范围、频率、缺失值和字段映射。
- 运行 Chronos-2 并显示真实值、预测中位数、原始与校准区间。
- 查看 Seasonal Naive（及可选 AutoETS）对比。
- 查看 L1 输入风险提示和 L2 性能退化确认事件。
- 打开历史任务，查看模型版本和预测配置，下载结果 CSV。
- 在系统总览页查看 Three.js 数据流场景；即使 3D 关闭也能完成所有核心业务操作。

### 10.3 测试与文档

- 接口输入错误有可读信息。
- 时间字段重复、缺失或乱序可以检测。
- 时间切分和校准段不与测试标签交叉使用。
- 未到达的真实值不参与误差统计。
- 原始与校准区间计算一致、可复现。
- 前端指标值来自后端结果，不是写死的占位数字。
- 模型和数据源可追溯。

软件著作权登记应遵照登记机构当前要求准备相应鉴别材料、申请文件和权属证明；不要将未经核实的固定页数视为法律硬要求。参考：[国家版权局相关规定入口](https://www.ncac.gov.cn/)。同时遵守 Chronos、前端库和数据集各自许可证。

---

## 11. Top 3 风险、触发条件与 Plan B

### 风险 1：本机 Chronos-2 运行不稳定或速度不够

- **触发条件：** W1 仍无法跑通官方 Quickstart，或固定小样例的推理耗时明显影响后续滚动实验。
- **影响：** 主模型流程阻塞。
- **Plan B（8 周内可交付）：** 使用官方 Chronos-Bolt-Tiny 作为实际推理模型，并把 Chronos-2 作为缓存样例或在可用机器上生成的离线结果；界面明确标注每一条结果的真实模型。继续交付数据校验、基线比较、区间可视化、历史记录和 CSV 导出。
- **禁止做法：** 把 Bolt-Tiny 的实时结果写成 Chronos-2。
- **资料：** [Chronos Releases](https://github.com/amazon-science/chronos-forecasting/releases)、[Chronos-2 模型卡](https://huggingface.co/amazon/chronos-2)、[Chronos-Bolt-Tiny 模型卡](https://huggingface.co/amazon/chronos-bolt-tiny)。

### 风险 2：校准/漂移方法没有明显改善，或者出现过宽区间

- **触发条件：** W5–W6 中静态校准未改善经验覆盖率，区间宽度变得不可用，或监测方法大量误报。
- **影响：** 方法增强的效果不稳定。
- **Plan B（8 周内可交付）：** 保留原始 Chronos 分位数区间、静态校准作为可比较选项、经验覆盖率/区间宽度指标，以及 L1/L2 监测日志。若校准结果无改善，如实呈现结果，不宣称成功；系统仍完成预测、模型比较、可靠性可视化、实验历史和导出。
- **进一步降级：** ACI 完全不做；只完成原始区间 + 静态校准基线。
- **资料：** [CQR](https://arxiv.org/abs/1905.03222)、[ACI](https://arxiv.org/abs/2106.00170)、[ECI (ICLR 2025)](https://proceedings.iclr.cc/paper_files/paper/2025/hash/cab5ae2704d3e01f06a92512a5376b87-Abstract-Conference.html)。

### 风险 3：3D 前端、第二数据集或其他增强挤占核心开发

- **触发条件：** W4 前没有最小可用 Demo；或 Three.js 场景频繁掉帧/与后端未打通；或第二数据集预处理占用超过预定时间。
- **影响：** 可能导致核心预测、测试和材料不完整。
- **Plan B（8 周内可交付）：** Vue + ECharts 完成全部业务页面；Three.js 只留下一个简化节点场景或在不支持 WebGL 时关闭。只用主数据集完成核心实验，第二领域作为附加项。完成数据导入、预测、区间校准、可靠性监测、历史记录、导出与用户手册。

### 11.4 最低 8 周可完成版本（严格保底）

1. 本机运行 Chronos-2 或 Chronos-Bolt-Tiny（清楚标识）。
2. 一个已核实来源与许可的公开数据集。
3. Seasonal Naive 基线。
4. 原始分位数区间与静态校准结果（若校准模块异常，则至少保留原始区间和覆盖率计算）。
5. 2D 预测曲线、指标、历史记录与 CSV 导出。
6. L2 已完成预测误差趋势；L1 输入风险提示可简化。
7. Three.js 可完全降级，不影响核心软件验收。
8. 用户手册、安装说明、测试结果和第三方许可清单。

---

## 12. 五维打分与一句话结论

这里评的是**系统毕设版本**，而不是对未来论文录用概率的预测；分数属于主观工程评估。

| 维度 | 分数（1–5） | 理由 |
|---|---:|---|
| A. 可行性 | 4 | 官方预训练模型可复用；设备性能必须 W1 实测。 |
| B. 系统完整性 | 4 | 数据集、预测、校准、可靠性监测、实验历史和导出构成完整闭环；Three.js 只作受控增强。 |
| C. 数据与评测可复现性 | 5 | 预注册主配置、时间块 bootstrap 95% CI、逐 horizon 校准和时间 gap 检查已列为必做项；真实时间依赖仍须在报告中说明。 |
| D. 创新/特色 | 3 | 区间校准及双层监测有实用价值，但相关方法已有研究；不声称算法首创。 |
| E. 成本与风险控制 | 5 | 不训练基础模型、无付费 API 依赖，云 GPU 可选；Plan B 可以按期交付。 |
| **总分** | **21/25** | 这是按工程与评测完整度更新的主观评分，不代表论文录用概率；算法原创性仍需文献查新。 |

**一句话结论：** 把 Chronos-2 做成可追溯、逐 horizon 校准、带 95% 块 bootstrap 不确定性报告，并区分输入变化与真实性能退化的完整系统；Three.js 做视觉入口、ECharts 做准确图表，动态选模与 ACI 作为增强而非按期交付的前提。

---

## 13. 项目参考链接

### 模型与官方代码

1. [Chronos 官方 GitHub](https://github.com/amazon-science/chronos-forecasting)
2. [Chronos 官方 README](https://github.com/amazon-science/chronos-forecasting/blob/main/README.md)
3. [Chronos Releases](https://github.com/amazon-science/chronos-forecasting/releases)
4. [Chronos-2 Quickstart Notebook](https://github.com/amazon-science/chronos-forecasting/blob/main/notebooks/chronos-2-quickstart.ipynb)
5. [Chronos-2 模型卡](https://huggingface.co/amazon/chronos-2)
6. [Chronos-2 技术报告](https://arxiv.org/abs/2510.15821)
7. [Chronos 原始论文](https://arxiv.org/abs/2403.07815)
8. [Chronos-Bolt-Tiny 模型卡](https://huggingface.co/amazon/chronos-bolt-tiny)

### 校准、漂移与评估研究

9. [Conformalized Quantile Regression](https://arxiv.org/abs/1905.03222)
10. [Adaptive Conformal Inference Under Distribution Shift](https://arxiv.org/abs/2106.00170)
11. [Conformal Inference for Online Prediction with Arbitrary Distribution Shifts (JMLR 2024)](https://jmlr.org/papers/v25/22-1218.html)
12. [Error-quantified Conformal Inference for Time Series (ICLR 2025)](https://proceedings.iclr.cc/paper_files/paper/2025/hash/cab5ae2704d3e01f06a92512a5376b87-Abstract-Conference.html)
13. [Neural Conformal Control for Time Series Forecasting (AAAI 2025)](https://ojs.aaai.org/index.php/AAAI/article/view/34029)
14. [Proceed / KDD 2025](https://arxiv.org/abs/2412.08435)
15. [OnlineTSF 官方研究代码](https://github.com/SJTU-DMTai/OnlineTSF)
16. [FEV GitHub](https://github.com/autogluon/fev)
17. [FEV 文档](https://autogluon.github.io/fev/latest/)

### 数据集

18. [UCI Household Electric Power Consumption](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption)
19. [UCI Metro Interstate Traffic Volume](https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume)
20. [UCI ElectricityLoadDiagrams20112014](https://archive.ics.uci.edu/dataset/321/electricityloaddiagrams20112014)
21. [ETDataset GitHub](https://github.com/zhouhaoyi/ETDataset)

### 统计推断与传统预测基线

- [Diebold & Mariano: Comparing Predictive Accuracy (1995)](https://www.tandfonline.com/doi/abs/10.1080/07350015.1995.10524599)
- [Block bootstrap 技术说明（scores）](https://scores.readthedocs.io/en/stable/tutorials/Block_Bootstrapping.html)
- [StatsForecast 官方 GitHub（含 AutoETS）](https://github.com/Nixtla/statsforecast)
- [scikit-learn HistGradientBoostingRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html)

### 前端、图表与许可

22. [Three.js 官方文档](https://threejs.org/docs/)
23. [Three.js 官方示例](https://threejs.org/examples/)
24. [Apache ECharts 官方文档](https://echarts.apache.org/)
25. [Vue 3 官方文档](https://vuejs.org/)
26. [FastAPI 官方文档](https://fastapi.tiangolo.com/)
27. [国家版权局](https://www.ncac.gov.cn/)
28. [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
29. [AWS EC2 On-Demand 定价](https://aws.amazon.com/ec2/pricing/on-demand/)

---

## 14. 开工检查表

- [ ] 确认本机实际硬件与可用显存；不要把评审文件里的 RTX 3060 Laptop 6GB 当作已确认事实。
- [ ] 固定 Chronos 官方版本；跑通 Quickstart 并保存一次成功输出。
- [ ] 下载并记录 UCI 数据来源、下载日期和许可证。
- [ ] 做连续子集的预测，先完成 Seasonal Naive 基线。
- [ ] 定义训练/验证/校准/测试时间段并冻结测试区间。
- [ ] 实现预测结果与真实值分离存储，以及防泄漏测试。
- [ ] 在 W3 前形成第一张可复现指标表。
- [ ] 在 W4 前交付从数据到预测再到图表的最小 Demo。
- [ ] 在 W5 完成静态区间校准和 L1/L2 的最小定义。
- [ ] W6 开始整理软件著作权相关文档与第三方许可清单。
- [ ] Three.js 只绑定真实状态；核心 2D 图表不能依赖 WebGL。
- [ ] W8 冻结版本，不再增加新算法和新页面。

**最终执行顺序：** 跑通 Chronos-2 → 数据导入与时间切分 → Seasonal Naive / AutoETS 基线 → 可追溯滚动评估 → 原始与校准区间 → L1/L2 可靠性监测 → Web 系统 + 受控 Three.js 总览 → 回归测试、文档与软著材料。
