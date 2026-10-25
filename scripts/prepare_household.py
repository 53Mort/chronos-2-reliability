"""W0：把 UCI Household 分钟级原始数据转换为小时级 Parquet，并输出数据质量报告。

用法：
    .\.venv\Scripts\python.exe scripts\prepare_household.py

输入：data/raw/household_power_consumption.zip（UCI 原始压缩包，内含单个 txt）
输出：data/interim/household_hourly.parquet
      data/interim/household_quality.json

注意：
- 本脚本只做格式与频率转换，不做插值/填充。缺失值处理规则留到后续按训练段统计量决定。
- 原始文件保留不覆盖。
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_ZIP = ROOT / "data" / "raw" / "household_power_consumption.zip"
OUT_DIR = ROOT / "data" / "interim"
OUT_PARQUET = OUT_DIR / "household_hourly.parquet"
OUT_REPORT = OUT_DIR / "household_quality.json"

VALUE_COLS = [
    "Global_active_power",
    "Global_reactive_power",
    "Voltage",
    "Global_intensity",
    "Sub_metering_1",
    "Sub_metering_2",
    "Sub_metering_3",
]


def load_raw() -> pd.DataFrame:
    df = pd.read_csv(
        RAW_ZIP,
        sep=";",
        na_values=["?"],
        dtype={"Date": "string", "Time": "string"},
        low_memory=False,
    )
    ts = pd.to_datetime(df["Date"] + " " + df["Time"], format="%d/%m/%Y %H:%M:%S")
    df = df.drop(columns=["Date", "Time"])
    df.index = ts
    df.index.name = "timestamp"
    return df[VALUE_COLS].astype("float64")


def build_report(raw: pd.DataFrame, hourly: pd.DataFrame) -> dict:
    expected = pd.date_range(hourly.index.min(), hourly.index.max(), freq="1h")
    missing_hours = expected.difference(hourly.index)
    target = hourly["Global_active_power"]
    return {
        "source": {
            "dataset": "UCI Individual Household Electric Power Consumption",
            "url": "https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption",
            "license": "CC BY 4.0",
            "raw_file": str(RAW_ZIP.relative_to(ROOT)),
        },
        "raw": {
            "rows": int(len(raw)),
            "start": str(raw.index.min()),
            "end": str(raw.index.max()),
            "freq": "1min（原始）",
            "missing_rate": {c: round(float(raw[c].isna().mean()), 6) for c in VALUE_COLS},
        },
        "hourly": {
            "rows": int(len(hourly)),
            "start": str(hourly.index.min()),
            "end": str(hourly.index.max()),
            "duplicated_timestamps": int(hourly.index.duplicated().sum()),
            "missing_hours": int(len(missing_hours)),
            "missing_hours_head": [str(t) for t in missing_hours[:10]],
            "target_missing_rate": round(float(target.isna().mean()), 6),
            "target_zero_rate": round(float((target == 0).mean()), 6),
            "target_describe": {k: round(float(v), 4) for k, v in target.describe().items()},
        },
        "note": "缺失值未做任何插值或填充；处理规则须在训练/验证段确定后写入预处理日志。",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[1/3] 读取原始数据: {RAW_ZIP}")
    raw = load_raw()
    print(f"      原始行数: {len(raw):,}  时间范围: {raw.index.min()} ~ {raw.index.max()}")

    print("[2/3] 重采样为小时级（均值）")
    hourly = raw.resample("1h").mean()
    hourly.index.name = "timestamp"
    print(f"      小时级行数: {len(hourly):,}")

    print(f"[3/3] 写出 {OUT_PARQUET.name}")
    hourly.reset_index().to_parquet(OUT_PARQUET, index=False)

    report = build_report(raw, hourly)
    OUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"      质量报告: {OUT_REPORT}")
    print(
        f"      目标列缺失率(小时级): {report['hourly']['target_missing_rate']:.4%}  "
        f"缺失小时数: {report['hourly']['missing_hours']}"
    )


if __name__ == "__main__":
    main()
