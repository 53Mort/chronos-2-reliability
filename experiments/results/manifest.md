# 实验结果清单（自动生成）

- 生成时间：2026-10-25T15:06:43+08:00
- Python：3.11.9（Windows-10-10.0.26200-SP0）
- git：`dfda467`（分支 master，未跟踪文件 2 个）
- 冻结配置：`experiments/configs/primary.yaml`（SHA-256 `fad45b12ead8`）
- 产物数量：53

## 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\run_all.py
```

- 本次仅重建清单，未运行任何脚本。

## 产物

| 文件 | 大小(KB) | SHA-256 | 修改时间 |
|---|---:|---|---|
| `experiments/results/baseline_comparison.csv` | 0.2 | `c1f07a2bd9691602` | 2026-10-25T12:56:44+08:00 |
| `experiments/results/baseline_per_horizon.csv` | 3.2 | `c045eabfed43b6e6` | 2026-10-25T12:56:44+08:00 |
| `experiments/results/bootstrap_ci.csv` | 1.7 | `c6d33dee4f306904` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/calibration_tables_test.csv` | 3.9 | `21af22bf42a762da` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/calibration_v2_by_hour.csv` | 2.9 | `1df4b76342467e9c` | 2026-10-25T14:50:38+08:00 |
| `experiments/results/calibration_v2_comparison.csv` | 1.3 | `1be8f522279f323d` | 2026-10-25T14:50:38+08:00 |
| `experiments/results/calibration_v2_meta.json` | 2.8 | `d9453ec4be5d08d6` | 2026-10-25T14:50:38+08:00 |
| `experiments/results/calibration_v2_per_horizon.csv` | 7.6 | `f4227c02518de0a7` | 2026-10-25T14:50:38+08:00 |
| `experiments/results/coverage_results.csv` | 0.7 | `70eb7d0caa3cdee0` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/drift_runs_test.csv` | 0.6 | `7457b6ed7300ff3b` | 2026-10-25T13:48:50+08:00 |
| `experiments/results/failure_analysis.md` | 15.7 | `804876b07b16d857` | 2026-10-25T14:59:47+08:00 |
| `experiments/results/hypotheses_final.json` | 2.3 | `2dc1bd7ae79016be` | 2026-10-25T13:48:50+08:00 |
| `experiments/results/main_results.csv` | 0.6 | `54330b68a0957ed0` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/monitoring_v2_hypothesis.json` | 1.9 | `5c50a44bce9dfc7f` | 2026-10-25T14:58:39+08:00 |
| `experiments/results/monitoring_v2_runs.csv` | 10.7 | `59ed1a6867b3394b` | 2026-10-25T14:58:39+08:00 |
| `experiments/results/monitoring_v2_summary.csv` | 1.0 | `0cfccd544a32ad44` | 2026-10-25T14:58:39+08:00 |
| `experiments/results/paired_diff.csv` | 0.5 | `245b310f8f57cc2f` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/per_horizon_test.csv` | 16.7 | `9babe71cc38a84d2` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/predictions_test_household_h24.parquet` | 456.5 | `7e1cab2de6065cf7` | 2026-10-25T13:44:06+08:00 |
| `experiments/results/predictions_test_household_h48.parquet` | 438.8 | `deb59ed1328f50ac` | 2026-10-25T13:46:25+08:00 |
| `experiments/results/predictions_test_metro_h24.parquet` | 342.4 | `2c06c50d68eb47f4` | 2026-10-25T13:48:21+08:00 |
| `experiments/results/w0_smoke_predictions.csv` | 1.8 | `4afdb9b24423c960` | 2026-10-25T12:27:39+08:00 |
| `experiments/results/w0_smoke_report.json` | 0.5 | `7929ad01e68b0c11` | 2026-10-25T12:27:39+08:00 |
| `experiments/results/w1_benchmark.csv` | 1.7 | `fc490488bce09c68` | 2026-10-25T12:26:42+08:00 |
| `experiments/results/w1_benchmark_bolt_reference.csv` | 1.6 | `e93f2ddb7147dcb3` | 2026-10-25T12:22:36+08:00 |
| `experiments/results/w1_benchmark_bolt_reference_meta.json` | 0.5 | `62a3f5adcef99143` | 2026-10-25T12:22:36+08:00 |
| `experiments/results/w1_benchmark_meta.json` | 0.4 | `54681ce15e8fb0e9` | 2026-10-25T12:26:42+08:00 |
| `experiments/results/w2_baseline_meta.json` | 0.8 | `5fff15056b52a18e` | 2026-10-25T12:56:44+08:00 |
| `experiments/results/w3_bootstrap_ci.csv` | 0.5 | `107e9664502dba3a` | 2026-10-25T12:58:26+08:00 |
| `experiments/results/w3_calibration_dryrun.csv` | 0.2 | `9419ed721eb72e33` | 2026-10-25T12:58:36+08:00 |
| `experiments/results/w3_calibration_table.csv` | 0.7 | `e6d5d155422dff02` | 2026-10-25T12:58:31+08:00 |
| `experiments/results/w3_meta.json` | 0.9 | `8a94a995fd3cc57d` | 2026-10-25T12:58:36+08:00 |
| `experiments/results/w3_metrics_by_horizon.csv` | 3.2 | `6a167a6a8a5302ac` | 2026-10-25T12:58:26+08:00 |
| `experiments/results/w3_metrics_summary.csv` | 0.2 | `bb41a0d0e9114a6a` | 2026-10-25T12:58:26+08:00 |
| `experiments/results/w3_paired_diff.csv` | 0.2 | `9096321dfbc780d5` | 2026-10-25T12:58:26+08:00 |
| `experiments/results/w3_predictions_val.parquet` | 352.3 | `b256ec63613799b1` | 2026-10-25T12:58:26+08:00 |
| `experiments/results/w3_purge_report.json` | 0.4 | `0670b0f2391ecfbb` | 2026-10-25T12:56:47+08:00 |
| `experiments/results/w5_calibration_eval.csv` | 0.3 | `85befb1d5b203702` | 2026-10-25T13:25:12+08:00 |
| `experiments/results/w5_calibration_table.csv` | 0.7 | `e6d5d155422dff02` | 2026-10-25T13:25:12+08:00 |
| `experiments/results/w5_drift_runs.csv` | 1.1 | `d4a0671a6b3642be` | 2026-10-25T13:25:34+08:00 |
| `experiments/results/w5_drift_summary.csv` | 0.2 | `0be6190c477173a2` | 2026-10-25T13:25:34+08:00 |
| `experiments/results/w5_hypotheses_preview.json` | 2.0 | `bb3ce540755bce4d` | 2026-10-25T13:25:35+08:00 |
| `experiments/results/w5_meta.json` | 0.6 | `a3f7bed788affc24` | 2026-10-25T13:25:35+08:00 |
| `experiments/results/w6_meta.json` | 0.9 | `867c846d3731aa87` | 2026-10-25T13:48:50+08:00 |
| `experiments/results/w7_smoke_report.json` | 1.9 | `305cf26857c39748` | 2026-10-25T15:06:33+08:00 |
| `experiments/configs/primary.yaml` | 4.1 | `fad45b12ead8bf24` | 2026-10-25T12:55:11+08:00 |
| `experiments/configs/splits.json` | 2.1 | `ffb2c14923f407aa` | 2026-10-25T12:54:27+08:00 |
| `experiments/configs/splits_metro.json` | 1.9 | `871edf95496fb9d3` | 2026-10-25T13:30:12+08:00 |
| `data/interim/.gitkeep` | 0.0 | `e3b0c44298fc1c14` | 2026-10-25T14:39:25+08:00 |
| `data/interim/household_clean.parquet` | 539.6 | `b7e5d3e20cdde34c` | 2026-10-25T12:54:27+08:00 |
| `data/interim/household_hourly.parquet` | 1038.4 | `7fee719ddf1c1471` | 2026-10-25T12:16:24+08:00 |
| `data/interim/household_quality.json` | 1.3 | `e2e6a72d22a37b87` | 2026-10-25T12:16:24+08:00 |
| `data/interim/metro_clean.parquet` | 328.6 | `6c04d7e68a5ff8a7` | 2026-10-25T13:30:12+08:00 |

## 说明

- W6 会解锁并一次性消费冻结测试段，默认不在流水线中重跑；需要时加 `--allow-test`。
- 清单只覆盖 `experiments/results`、`experiments/configs`、`data/interim`；`data/raw` 原始下载件不参与哈希。
- 复核一致性：`scripts/run_all.py --verify`。
