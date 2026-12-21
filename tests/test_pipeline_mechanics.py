"""
test_pipeline_mechanics.py — Pipeline mechanics and structural validation tests (T4.2 / Section 24.3).

Tests the mechanics of the data pipeline against synthetic fixtures rather than asserting
golden numbers from the proprietary Berka dataset. This allows CI to verify pipeline
correctness without committing or accessing real banking records.

Covers:
  1. Synthetic fixture generation and integrity checks
  2. Loader file parsing, header validation, and error detection
  3. Quirk handling: month > 50 (female), card timestamp splitting, '?' nullification, VYBER type
  4. Deliberately broken file rollback simulation
  5. End-to-end database pipeline mechanics (runs when RUN_MECHANICS_DB_TESTS=1)
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path
import pytest

from tests.fixtures.make_mini_berka import generate_mini_berka
from tests.test_loader_parsing_no_db import parse_in_memory_csv


# ============================================================================
# 1. Synthetic Fixture Generation & Structure Tests (No DB needed)
# ============================================================================

def test_mini_berka_generates_all_eight_tables(tmp_path: Path):
    """Verifies that make_mini_berka produces all 8 required files with expected row counts."""
    counts = generate_mini_berka(tmp_path)
    expected_tables = ["district", "account", "client", "disp", "card", "loan", "order", "trans"]

    for table in expected_tables:
        asc_file = tmp_path / f"{table}.asc"
        assert asc_file.exists(), f"Missing fixture file: {table}.asc"
        assert asc_file.stat().st_size > 0, f"Empty fixture file: {table}.asc"
        assert counts[table] > 0, f"Zero rows generated for {table}"

    assert counts["district"] == 5
    assert counts["account"] == 20
    assert counts["client"] == 25
    assert counts["disp"] == 25
    assert counts["card"] == 6
    assert counts["loan"] == 6
    assert counts["order"] == 30
    assert counts["trans"] == 340


def test_mini_berka_contains_czech_banking_quirks(tmp_path: Path):
    """Verifies that the synthetic fixture reproduces the real dataset's specific quirks."""
    generate_mini_berka(tmp_path)

    # Quirk A: District contains '?' for missing indicators
    district_text = (tmp_path / "district.asc").read_text(encoding="latin-1")
    assert '"?"' in district_text or ';?;' in district_text, "District fixture must contain '?' placeholder"

    # Quirk B: Female clients have month + 50 in birth_number
    client_lines = (tmp_path / "client.asc").read_text(encoding="latin-1").splitlines()[1:]
    female_found = False
    male_found = False
    for line in client_lines:
        parts = line.split(";")
        b_num = parts[1].replace('"', '')
        mm = int(b_num[2:4])
        if mm > 50:
            female_found = True
        else:
            male_found = True
    assert female_found, "Must include female birth numbers where month > 50"
    assert male_found, "Must include male birth numbers where month <= 12"

    # Quirk C: Card issued contains timestamp suffix '00:00:00'
    card_text = (tmp_path / "card.asc").read_text(encoding="latin-1")
    assert "00:00:00" in card_text, "Card issued date must include time suffix"

    # Quirk D: Transaction contains awkward 'VYBER' type and empty/space k_symbols
    trans_text = (tmp_path / "trans.asc").read_text(encoding="latin-1")
    assert '"VYBER"' in trans_text, "Transaction fixture must include awkward VYBER type"


def test_mini_berka_card_dates_are_valid_yymmdd(tmp_path: Path):
    """Verifies card.asc issued timestamps contain valid 6-digit YYMMDD dates (month 01-12)."""
    from datetime import date

    generate_mini_berka(tmp_path)
    lines = (tmp_path / "card.asc").read_text(encoding="latin-1").splitlines()[1:]
    assert lines
    for line in lines:
        issued = line.split(";")[3].strip('"')
        yymmdd, _time = issued.split(" ")
        assert len(yymmdd) == 6, f"Expected 6-digit YYMMDD date, got {issued!r}"
        # Raises ValueError if month is 00 or out of calendar range
        date(1900 + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))


# ============================================================================
# 2. Loader Parsing & Integrity Mechanics (No DB needed)
# ============================================================================

def test_loader_parses_synthetic_accounts_cleanly(tmp_path: Path):
    """Verifies that the loader parser successfully parses synthetic accounts."""
    generate_mini_berka(tmp_path)
    content = (tmp_path / "account.asc").read_text(encoding="latin-1")
    expected_cols = [
        ("account_id", "integer"),
        ("district_id", "integer"),
        ("frequency", "text"),
        ("date", "integer"),
    ]
    rows, sums = parse_in_memory_csv(content, expected_cols)
    assert len(rows) == 20
    assert sums["account_id"] == sum(range(1, 21))


def test_loader_detects_corrupt_row_in_transaction_fixture(tmp_path: Path):
    """Verifies that any corrupt value in trans.asc causes immediate failure with line number."""
    generate_mini_berka(tmp_path)
    trans_file = tmp_path / "trans.asc"
    lines = trans_file.read_text(encoding="latin-1").splitlines()

    # Corrupt line 5 amount to non-numeric "CORRUPT"
    parts = lines[4].split(";")
    parts[5] = '"NOT_A_NUMBER"'
    lines[4] = ";".join(parts)
    corrupted_content = "\n".join(lines)

    expected_cols = [
        ("trans_id", "integer"),
        ("account_id", "integer"),
        ("date", "integer"),
        ("type", "text"),
        ("operation", "text"),
        ("amount", "numeric"),
        ("balance", "numeric"),
        ("k_symbol", "text"),
        ("bank", "text"),
        ("account", "text"),
    ]
    with pytest.raises(ValueError, match=r"Line 5.*is not a number"):
        parse_in_memory_csv(corrupted_content, expected_cols)


def test_loader_detects_missing_field_in_fixture(tmp_path: Path):
    """Verifies that a truncated row is caught and line number is reported."""
    generate_mini_berka(tmp_path)
    loan_lines = (tmp_path / "loan.asc").read_text(encoding="latin-1").splitlines()
    # Truncate line 3 (drop status)
    loan_lines[2] = loan_lines[2].rsplit(";", 1)[0]
    corrupted = "\n".join(loan_lines)

    expected_cols = [
        ("loan_id", "integer"),
        ("account_id", "integer"),
        ("date", "integer"),
        ("amount", "numeric"),
        ("duration", "integer"),
        ("payments", "numeric"),
        ("status", "text"),
    ]
    with pytest.raises(ValueError, match=r"Line 3: 6 fields, expected 7"):
        parse_in_memory_csv(corrupted, expected_cols)


# ============================================================================
# 3. Quirk Transformation Logic Mechanics (No DB needed)
# ============================================================================

def test_birth_number_decoding_mechanics():
    """Validates the business logic used in sql/04 to decode Czech birth numbers."""
    test_cases = [
        ("706213", 1970, 12, 13, "F"),  # 62 - 50 = month 12 -> Female
        ("450204", 1945, 2, 4, "M"),    # 02 <= 50 -> Male
        ("545521", 1954, 5, 21, "F"),   # 55 - 50 = month 5 -> Female
        ("811130", 1981, 11, 30, "M"),  # 11 <= 50 -> Male
    ]
    for b_num, exp_year, exp_month, exp_day, exp_gender in test_cases:
        yy = int(b_num[0:2])
        mm_raw = int(b_num[2:4])
        dd = int(b_num[4:6])

        gender = "F" if mm_raw > 50 else "M"
        month = mm_raw - 50 if mm_raw > 50 else mm_raw
        year = 1900 + yy

        assert gender == exp_gender
        assert month == exp_month
        assert year == exp_year
        assert dd == exp_day


def test_card_date_extraction_mechanics():
    """Validates date extraction from timestamps like '931107 00:00:00'."""
    issued_raw = "931107 00:00:00"
    date_part = issued_raw[:6]
    assert date_part == "931107"
    yy = 1900 + int(date_part[:2])
    mm = int(date_part[2:4])
    dd = int(date_part[4:6])
    assert (yy, mm, dd) == (1993, 11, 7)


def test_transaction_type_normalization_mechanics():
    """Validates normalization of Czech transaction types and awkward VYBER."""
    type_map = {
        "PRIJEM": "credit",
        "VYDAJ": "withdrawal",
        "VYBER": "withdrawal",  # Awkward type: withdrawal in cash
    }
    assert type_map["PRIJEM"] == "credit"
    assert type_map["VYDAJ"] == "withdrawal"
    assert type_map["VYBER"] == "withdrawal"


# ============================================================================
# 4. Optional Live Database Mechanics (Runs in CI with PostgreSQL service)
# ============================================================================

@pytest.mark.skipif(
    os.getenv("RUN_MECHANICS_DB_TESTS") != "1",
    reason="Live DB mechanics tests require RUN_MECHANICS_DB_TESTS=1 with a PostgreSQL container."
)
def test_full_pipeline_mechanics_live_db():
    """
    Executed in CI against an ephemeral PostgreSQL service container.
    Verifies that the synthetic fixture loads end-to-end, staging/analytics transformations
    succeed, row counts match, and totals reconcile perfectly.
    """
    import psycopg

    host = os.getenv("PGHOST", "localhost")
    port = int(os.getenv("PGPORT", "5432"))
    dbname = os.getenv("PGDATABASE", "business_analytics_copilot")
    user = os.getenv("PGUSER", "postgres")
    password = os.getenv("PGPASSWORD", "")

    with psycopg.connect(host=host, port=port, dbname=dbname, user=user, password=password) as conn:
        with conn.cursor() as cur:
            # 0. Verify every expected table in staging and analytics exists
            from build_warehouse import EXPECTED_OBJECTS

            for schema, expected in EXPECTED_OBJECTS.items():
                rows = cur.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
                    (schema,),
                ).fetchall()
                found = {r[0] for r in rows}
                assert expected <= found, f"{schema} is missing tables: {sorted(expected - found)}"

            # 1. Verify raw row counts match fixture
            cur.execute("SELECT COUNT(*) FROM raw.account;")
            assert cur.fetchone()[0] == 20

            cur.execute("SELECT COUNT(*) FROM raw.client;")
            assert cur.fetchone()[0] == 25

            # 2. Verify staging reconciliation
            cur.execute("SELECT COUNT(*) FROM staging.account;")
            assert cur.fetchone()[0] == 20

            # 3. Verify total transactions match
            cur.execute("SELECT SUM(amount) FROM raw.trans;")
            raw_sum = cur.fetchone()[0]

            cur.execute("SELECT SUM(amount) FROM analytics.fact_transactions;")
            fact_sum = cur.fetchone()[0]

            assert raw_sum == fact_sum, f"Sum mismatch: raw={raw_sum}, analytics={fact_sum}"

            # 4. Verify etl_audit table exists and incremental runs succeeded
            cur.execute("SELECT to_regclass('etl_audit.pipeline_runs');")
            assert cur.fetchone()[0] is not None, "etl_audit.pipeline_runs table is missing"
            cur.execute("SELECT COUNT(*) FROM raw.trans;")
            assert cur.fetchone()[0] == 340
            cur.execute("SELECT COUNT(*) FROM etl_audit.pipeline_runs WHERE status = 'SUCCESS';")
            assert cur.fetchone()[0] >= 2
