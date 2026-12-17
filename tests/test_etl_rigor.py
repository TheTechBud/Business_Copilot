"""
test_etl_rigor.py - Unit tests for Phase 2 Data Engineering rigor:
  - Structured ETL logging (text and JSON formats)
  - Bounded exponential-backoff retries on transient DB errors vs fail-fast on deterministic errors
  - High-watermark incremental row filtering
  - Bronze Parquet export & year partitioning on synthetic fixtures
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
import psycopg
import pytest

from etl_utils import configure_etl_logging, filter_incremental_rows, retry_on_transient
from export_bronze_parquet import export_all_bronze_parquet
from tests.fixtures.make_mini_berka import generate_mini_berka


def test_retry_succeeds_after_transient_operational_error():
    attempts = 0
    delays: list[float] = []

    def flaky():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise psycopg.OperationalError("connection reset by peer")
        return "connected"

    result = retry_on_transient(
        flaky,
        max_attempts=3,
        base_delay=0.25,
        sleep_fn=delays.append,
    )
    assert result == "connected"
    assert attempts == 3
    assert delays == [0.25, 0.5]


def test_retry_does_not_retry_deterministic_value_error():
    attempts = 0

    def bad_schema():
        nonlocal attempts
        attempts += 1
        raise ValueError("header mismatch")

    with pytest.raises(ValueError, match="header mismatch"):
        retry_on_transient(bad_schema, max_attempts=3, sleep_fn=lambda _: None)

    assert attempts == 1


def test_retry_raises_after_exhausting_max_attempts():
    attempts = 0

    def always_down():
        nonlocal attempts
        attempts += 1
        raise psycopg.OperationalError("timeout")

    with pytest.raises(psycopg.OperationalError, match="timeout"):
        retry_on_transient(always_down, max_attempts=3, base_delay=0.1, sleep_fn=lambda _: None)

    assert attempts == 3


def test_configure_etl_logging_json_format(capsys):
    logger = configure_etl_logging("test.etl.json", level="INFO", json_format=True)
    logger.info("batch loaded %d rows", 42)
    captured = capsys.readouterr()
    payload = json.loads(captured.err.strip())
    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.etl.json"
    assert payload["message"] == "batch loaded 42 rows"
    assert "timestamp" in payload


def test_configure_etl_logging_text_format(capsys):
    logger = configure_etl_logging("test.etl.text", level="WARNING", json_format=False)
    assert logger.level == logging.WARNING
    logger.info("ignored info")
    logger.warning("disk threshold")
    captured = capsys.readouterr()
    assert "ignored info" not in captured.err
    assert "[WARNING] test.etl.text: disk threshold" in captured.err


def test_filter_incremental_rows_respects_strict_watermark():
    rows = [
        [1, 970101, "100.00"],
        [2, 970615, "200.00"],
        [3, 980101, "300.00"],
        [4, None, "400.00"],
    ]

    # Initial load (watermark=None) keeps all non-null date rows
    all_kept, wm1 = filter_incremental_rows(rows, date_col_idx=1, watermark=None)
    assert [r[0] for r in all_kept] == [1, 2, 3]
    assert wm1 == 980101

    # Incremental load with watermark=970615 keeps only strictly newer rows (980101)
    inc_kept, wm2 = filter_incremental_rows(rows, date_col_idx=1, watermark=970615)
    assert [r[0] for r in inc_kept] == [3]
    assert wm2 == 980101

    # Re-running at current high-watermark yields zero rows (idempotent)
    rerun_kept, wm3 = filter_incremental_rows(rows, date_col_idx=1, watermark=980101)
    assert rerun_kept == []
    assert wm3 == 980101


def test_export_bronze_parquet_partitions_and_preserves_counts(tmp_path: Path):
    raw_dir = tmp_path / "raw"
    bronze_dir = tmp_path / "bronze"
    expected_counts = generate_mini_berka(raw_dir)

    exported = export_all_bronze_parquet(in_dir=raw_dir, out_dir=bronze_dir)
    assert exported == expected_counts

    # Verify trans is partitioned by year=YYYY and round-trips exact row count
    trans_parts = list((bronze_dir / "trans").glob("year=*/trans.parquet"))
    assert len(trans_parts) >= 1
    trans_df = pd.concat([pd.read_parquet(p) for p in trans_parts], ignore_index=True)
    assert len(trans_df) == expected_counts["trans"]

    # Verify non-date-partitioned dimension table
    district_df = pd.read_parquet(bronze_dir / "district" / "district.parquet")
    assert len(district_df) == expected_counts["district"]
