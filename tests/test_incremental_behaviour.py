"""
test_incremental_behaviour.py - Live DB tests for loader correctness and dynamic dim_date (T5-T9).

Guarded by RUN_MECHANICS_DB_TESTS=1. Always writes synthetic fixtures into tmp_path
(never Data/raw/) and resets the test database schemas before each test.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

import load_raw_data
from db_config import DB_SETTINGS
from tests.fixtures.make_mini_berka import generate_mini_berka

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MECHANICS_DB_TESTS") != "1",
    reason="Live DB incremental tests require RUN_MECHANICS_DB_TESTS=1 with PostgreSQL.",
)


def _connect():
    return psycopg.connect(password=os.environ.get("PGPASSWORD", ""), autocommit=True, **DB_SETTINGS)


def _reset_schemas() -> None:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS raw, staging, analytics, ml, etl_audit CASCADE;")
            cur.execute((SQL_DIR / "01_create_raw_schema.sql").read_text(encoding="utf-8"))
            cur.execute((SQL_DIR / "00_create_etl_audit.sql").read_text(encoding="utf-8"))


@pytest.fixture
def mini_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fresh schemas + deterministic mini Berka fixture in tmp_path."""
    _reset_schemas()
    raw_dir = tmp_path / "mini_raw"
    generate_mini_berka(raw_dir)
    monkeypatch.setattr(load_raw_data, "DATA_DIR", raw_dir)
    monkeypatch.setattr(load_raw_data, "DB_SETTINGS", dict(DB_SETTINGS))
    monkeypatch.setattr("builtins.input", lambda _: "RELOAD")
    return raw_dir


def test_full_and_reload_are_audited(mini_env: Path):
    """T5: full load and --reload must write RUNNING->SUCCESS audit rows with accurate modes."""
    load_raw_data.main([])
    load_raw_data.main(["--reload"])

    with _connect() as conn:
        rows = conn.execute(
            "SELECT mode, status, rows_extracted, rows_loaded FROM etl_audit.pipeline_runs ORDER BY run_id"
        ).fetchall()

    assert len(rows) == 2
    assert rows[0][0] == "full" and rows[0][1] == "SUCCESS" and rows[0][3] > 0
    assert rows[1][0] == "reload" and rows[1][1] == "SUCCESS" and rows[1][3] > 0
    assert rows[0][2] == rows[0][3]


def test_failed_incremental_run_is_audited_and_rolled_back(mini_env: Path):
    """T5: a corrupt numeric row rolls back raw data AND persists a FAILED audit row."""
    load_raw_data.main([])
    with (mini_env / "trans.asc").open("a", encoding="latin-1") as f:
        f.write('343;20;990106;"PRIJEM";"VKLAD";NOT_A_NUMBER;1.00;"";;\n')

    with pytest.raises(ValueError, match="NOT_A_NUMBER"):
        load_raw_data.main(["--incremental"])

    with _connect() as conn:
        trans_count = conn.execute("SELECT COUNT(*) FROM raw.trans").fetchone()[0]
        last_run = conn.execute(
            "SELECT mode, status, error_message FROM etl_audit.pipeline_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()

    assert trans_count == 340
    assert last_run is not None
    assert last_run[0] == "incremental"
    assert last_run[1] == "FAILED"
    assert last_run[2] and "NOT_A_NUMBER" in last_run[2]


def test_reload_resets_stale_watermark(mini_env: Path):
    """T6: --reload must reset etl_audit.watermarks.last_watermark to MAX(raw.trans.date)."""
    load_raw_data.main([])
    with (mini_env / "trans.asc").open("a", encoding="latin-1") as f:
        f.write('341;20;990105;"PRIJEM";"VKLAD";500.00;22910.00;"";;\n')
    load_raw_data.main(["--incremental"])

    # Rewrite trans.asc removing the 990105 row so max date drops back to 981223
    lines = (mini_env / "trans.asc").read_text(encoding="latin-1").splitlines(keepends=True)
    (mini_env / "trans.asc").write_text(
        "".join(line for line in lines if not line.startswith("341;")),
        encoding="latin-1",
    )

    load_raw_data.main(["--reload"])

    with _connect() as conn:
        wm = conn.execute(
            "SELECT last_watermark FROM etl_audit.watermarks WHERE pipeline_name = %s",
            (load_raw_data.PIPELINE_NAME,),
        ).fetchone()
        max_date = conn.execute("SELECT MAX(date) FROM raw.trans").fetchone()[0]

    assert wm is not None
    assert wm[0] == max_date


def test_late_arriving_rows_within_lookback_are_loaded(mini_env: Path):
    """T7: default 7-day lookback captures slightly late rows and skips much older ones."""
    load_raw_data.main([])
    load_raw_data.main(["--incremental"])  # sets watermark to 981223

    # 342 is 3 days before 981223 (inside 7-day lookback); 343 is ~6 months older (outside)
    with (mini_env / "trans.asc").open("a", encoding="latin-1") as f:
        f.write('342;20;981220;"PRIJEM";"VKLAD";700.00;23610.00;"";;\n')
        f.write('343;20;980601;"PRIJEM";"VKLAD";800.00;24410.00;"";;\n')

    load_raw_data.main(["--incremental"])

    with _connect() as conn:
        ids = [
            r[0]
            for r in conn.execute(
                "SELECT trans_id FROM raw.trans WHERE trans_id IN (342, 343) ORDER BY 1"
            ).fetchall()
        ]

    assert ids == [342]


def test_incremental_applies_updates_and_is_idempotent(mini_env: Path):
    """T8: updating an existing loan applies via IS DISTINCT FROM; unchanged re-run loads 0."""
    load_raw_data.main([])
    load_raw_data.main(["--incremental"])

    loan_path = mini_env / "loan.asc"
    old_text = loan_path.read_text(encoding="latin-1")
    new_text = old_text.replace(
        '101;1;940510;50000;12;4166.67;"A"',
        '101;1;940510;50000;12;4166.67;"D"',
    )
    assert old_text != new_text
    loan_path.write_text(new_text, encoding="latin-1")

    load_raw_data.main(["--incremental"])
    with _connect() as conn:
        status = conn.execute("SELECT status FROM raw.loan WHERE loan_id = 101").fetchone()[0]
        loaded_after_update = conn.execute(
            "SELECT rows_loaded FROM etl_audit.pipeline_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()[0]

    assert status == "D"
    assert loaded_after_update >= 1

    # Re-running with no source changes must report 0 loaded rows
    load_raw_data.main(["--incremental"])
    with _connect() as conn:
        loaded_after_noop = conn.execute(
            "SELECT rows_loaded FROM etl_audit.pipeline_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()[0]
    assert loaded_after_noop == 0


def test_1999_transaction_reaches_analytics_dim_date(mini_env: Path):
    """T9: dynamic dim_date expands to cover post-1998 rows without FK failure."""
    load_raw_data.main([])
    with (mini_env / "trans.asc").open("a", encoding="latin-1") as f:
        f.write('341;20;990105;"PRIJEM";"VKLAD";500.00;22910.00;"";;\n')
    load_raw_data.main(["--incremental"])

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute((SQL_DIR / "04_create_staging.sql").read_text(encoding="utf-8"))
            cur.execute((SQL_DIR / "06_create_analytics.sql").read_text(encoding="utf-8"))
            max_dim_date = cur.execute("SELECT MAX(full_date)::text FROM analytics.dim_date").fetchone()[0]
            dim_count = cur.execute("SELECT COUNT(*) FROM analytics.dim_date").fetchone()[0]

    assert max_dim_date >= "1999-01-05"
    # Whole calendar years 1993..1999: 6*365 + 1 (1996 leap) + 365 (1999) = 2556 days
    assert dim_count == 2556


def test_incremental_streaming_chunks_and_rollback(mini_env: Path, monkeypatch: pytest.MonkeyPatch):
    """E15: streaming in small chunks loads all rows and rolls back earlier chunks on later error."""
    monkeypatch.setattr(load_raw_data, "INCREMENTAL_CHUNK_SIZE", 50)
    load_raw_data.main(["--incremental"])

    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM raw.trans").fetchone()[0]
        wm = conn.execute(
            "SELECT last_watermark FROM etl_audit.watermarks WHERE pipeline_name = %s",
            (load_raw_data.PIPELINE_NAME,),
        ).fetchone()[0]
    assert count == 340
    assert wm == 981223

    # Append 6 valid new rows + 1 corrupt row past a chunk_size=3 boundary; earlier chunk must roll back
    monkeypatch.setattr(load_raw_data, "INCREMENTAL_CHUNK_SIZE", 3)
    with (mini_env / "trans.asc").open("a", encoding="latin-1") as f:
        for i in range(1, 7):
            f.write(f'{340 + i};20;99010{i};"PRIJEM";"VKLAD";100.00;{22000 + i * 100}.00;"";;\n')
        f.write('399;20;990107;"PRIJEM";"VKLAD";BAD_AMT;1.00;"";;\n')

    with pytest.raises(ValueError, match="BAD_AMT"):
        load_raw_data.main(["--incremental"])

    with _connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM raw.trans").fetchone()[0] == 340
        last_status = conn.execute(
            "SELECT status FROM etl_audit.pipeline_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()[0]
    assert last_status == "FAILED"
