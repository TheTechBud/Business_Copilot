"""
export_bronze_parquet.py - Export raw Berka .asc files into lakehouse-ready Bronze Parquet partitions.

Usage:
    python src/export_bronze_parquet.py
    python src/export_bronze_parquet.py --in-dir Data/raw --out-dir Data/bronze
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from etl_utils import configure_etl_logging

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_IN_DIR = PROJECT_DIR / "Data" / "raw"
DEFAULT_OUT_DIR = PROJECT_DIR / "Data" / "bronze"

TABLES = [
    "district",
    "account",
    "client",
    "disp",
    "card",
    "loan",
    "order",
    "trans",
]

PARTITIONED_DATE_TABLES = {"trans", "account", "loan"}

logger = configure_etl_logging("etl.bronze_parquet")


def export_table_to_parquet(
    table: str,
    in_dir: Path,
    out_dir: Path,
) -> dict[str, int]:
    """Convert a single semicolon-delimited .asc file to Bronze Parquet (partitioned by year where applicable)."""
    src_path = in_dir / f"{table}.asc"
    if not src_path.is_file():
        raise FileNotFoundError(f"Missing source file: {src_path}")

    df = pd.read_csv(
        src_path,
        sep=";",
        quotechar='"',
        encoding="latin-1",
        dtype=str,
        keep_default_na=False,
    )
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.replace("", pd.NA)

    target_dir = out_dir / table
    target_dir.mkdir(parents=True, exist_ok=True)

    if table in PARTITIONED_DATE_TABLES and "date" in df.columns:
        df["year"] = 1900 + (pd.to_numeric(df["date"], errors="raise") // 10000)
        for year_val, part_df in df.groupby("year", sort=True):
            part_dir = target_dir / f"year={int(year_val)}"
            part_dir.mkdir(parents=True, exist_ok=True)
            part_df.drop(columns=["year"]).to_parquet(
                part_dir / f"{table}.parquet",
                index=False,
                compression="snappy",
            )
    else:
        df.to_parquet(
            target_dir / f"{table}.parquet",
            index=False,
            compression="snappy",
        )

    logger.info("Exported Bronze Parquet for %s (%d rows) -> %s", table, len(df), target_dir)
    return {"table": table, "rows": int(len(df))}


def export_all_bronze_parquet(
    in_dir: Path = DEFAULT_IN_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict[str, int]:
    """Export all 8 Berka tables to Bronze Parquet and return `{table: row_count}`."""
    counts: dict[str, int] = {}
    for table in TABLES:
        res = export_table_to_parquet(table, in_dir, out_dir)
        counts[table] = res["rows"]
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export raw .asc files to Bronze Parquet.")
    parser.add_argument("--in-dir", type=Path, default=DEFAULT_IN_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    counts = export_all_bronze_parquet(args.in_dir, args.out_dir)
    logger.info("Bronze Parquet export complete: %s", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
