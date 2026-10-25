# 第三方组件与数据许可清单

本项目为本科毕业设计，仅用于教学与研究演示。以下为直接依赖的组件与数据来源及其许可。
发布、答辩提交或申请软件著作权时，请保留本清单；若再分发数据，需同时遵守原数据集许可。

## 1. 模型与推理框架

| 组件 | 版本 | 许可 | 说明 |
|---|---|---|---|
| `chronos-forecasting`（PyPI 包） | 2.3.2 | Apache-2.0 | 官方推理接口 |
| `amazon/chronos-2`（权重） | 120M 参数 | Apache-2.0 | 主模型，本项目不做任何微调 |
| `amazon/chronos-bolt-tiny`（权重） | 9M 参数 | Apache-2.0 | 仅作效率对照；未进入主实验 |
| `torch` | 2.5.1+cu121 | BSD-3-Clause | 深度学习运行时 |
| `transformers` | 4.57.6 | Apache-2.0 | 模型加载 |
| `scikit-learn` | 1.9.1 | BSD-3-Clause | HistGradientBoosting 强基线 |

> 注意：Chronos-Bolt 只在 0.1–0.9 分位数上训练，无法直接输出 90% 区间。若后续把 Bolt 作为回退模型，名义覆盖水平必须改为 80%，并在界面与报告中注明真实模型名。

## 2. 数据

| 数据集 | 来源 | 许可 | 本项目使用方式 |
|---|---|---|---|
| UCI Individual Household Electric Power Consumption | https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption | CC BY 4.0 | 主数据集，分钟级重采样为小时级 |
| UCI Metro Interstate Traffic Volume | https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume | CC BY 4.0 | 跨领域验证，保留 2015-06 之后区间 |

约定：
1. 仓库**不提交**原始数据压缩包与派生 Parquet（体积大且属于第三方数据），只提交下载与预处理脚本。
2. 论文与答辩材料中需标注数据集名称、来源 URL、许可与下载日期。
3. 派生数据的清洗规则记录在 `docs/data_dictionary.md` 与 `experiments/configs/splits*.json`。

## 3. 后端

| 组件 | 版本 | 许可 |
|---|---|---|
| FastAPI | 0.162.0 | MIT |
| Starlette | 1.10.0 | BSD-3-Clause |
| Uvicorn | 0.54.0 | BSD-3-Clause |
| pandas | 3.1.0 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause |
| pyarrow | 26.0.0 | Apache-2.0 |
| pydantic | 2.14.1 | MIT |
| pytest（开发依赖） | 9.1.1 | MIT |

完整版本见根目录 `requirements.txt`。

## 4. 前端

| 组件 | 版本 | 许可 |
|---|---|---|
| Vue | 3.5.x | MIT |
| Vue Router | 4.5.x | MIT |
| Vite | 6.x | MIT |
| Apache ECharts | 5.6.x | Apache-2.0 |
| Three.js | 0.170.x | MIT |
| TypeScript（开发依赖） | 5.7.x | Apache-2.0 |

## 5. 合规说明

- 本项目**不调用任何付费预测 API**，不训练基础模型。
- 界面与报告中出现的模型名称均为实际运行的模型，不存在把 Bolt 结果标注为 Chronos-2 的情况。
- 引用 Chronos 与 conformal 相关方法时，应在论文参考文献中列出对应论文，不宣称算法原创。
