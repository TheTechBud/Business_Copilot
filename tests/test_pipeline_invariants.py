"""
test_pipeline_invariants.py - Dataset-independent warehouse invariant checks (T11 / E18).

Runs against whichever dataset is loaded in PostgreSQL (e.g. CI's 340-row synthetic fixture
or the full 1.05M-row Berka dataset). Guarded by RUN_MECHANICS_DB_TESTS=1.
"""

from __future__ import annotations

import os

import psycopg
import pytest

from build_warehouse import EXPECTED_OBJECTS
from db_config import DB_SETTINGS

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MECHANICS_DB_TESTS") != "1",
    reason="Live DB invariant tests require RUN_MECHANICS_DB_TESTS=1 with PostgreSQL.",
)


@pytest.fixture
def db_cur():
    with psycopg.connect(password=os.environ.get("PGPASSWORD", ""), **DB_SETTINGS) as conn:
        with conn.cursor() as cur:
            yield cur


def test_expected_tables_exist(db_cur):
    for schema, expected in EXPECTED_OBJECTS.items():
        rows = db_cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
            (schema,),
        ).fetchall()
        found = {r[0] for r in rows}
        assert expected <= found, f"{schema} missing tables: {sorted(expected - found)}"


def test_trans_row_counts_reconcile(db_cur):
    raw_cnt = db_cur.execute("SELECT COUNT(*) FROM raw.trans").fetchone()[0]
    stg_cnt = db_cur.execute("SELECT COUNT(*) FROM staging.trans").fetchone()[0]
    fct_cnt = db_cur.execute("SELECT COUNT(*) FROM analytics.fact_transactions").fetchone()[0]
    assert raw_cnt == stg_cnt == fct_cnt, (
        f"Transaction row mismatch: raw={raw_cnt}, staging={stg_cnt}, fact={fct_cnt}"
    )


def test_trans_amount_sums_reconcile(db_cur):
    raw_sum = db_cur.execute("SELECT SUM(amount) FROM raw.trans").fetchone()[0]
    fct_sum = db_cur.execute("SELECT SUM(amount) FROM analytics.fact_transactions").fetchone()[0]
    assert raw_sum == fct_sum, f"Amount sum mismatch: raw={raw_sum}, fact={fct_sum}"


def test_trans_signed_amount_sums_reconcile(db_cur):
    stg_signed = db_cur.execute("SELECT SUM(signed_amount) FROM staging.trans").fetchone()[0]
    fct_signed = db_cur.execute("SELECT SUM(signed_amount) FROM analytics.fact_transactions").fetchone()[0]
    assert stg_signed == fct_signed, f"Signed sum mismatch: staging={stg_signed}, fact={fct_signed}"


def test_no_orphan_foreign_keys_in_facts(db_cur):
    checks = {
        "fact_transactions.date_key": (
            "SELECT COUNT(*) FROM analytics.fact_transactions f "
            "LEFT JOIN analytics.dim_date d ON d.date_key = f.date_key WHERE d.date_key IS NULL"
        ),
        "fact_transactions.account_id": (
            "SELECT COUNT(*) FROM analytics.fact_transactions f "
            "LEFT JOIN analytics.dim_account a ON a.account_id = f.account_id WHERE a.account_id IS NULL"
        ),
        "fact_transactions.txn_category": (
            "SELECT COUNT(*) FROM analytics.fact_transactions f "
            "LEFT JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category "
            "WHERE c.txn_category IS NULL"
        ),
        "fact_loans.date_key": (
            "SELECT COUNT(*) FROM analytics.fact_loans l "
            "LEFT JOIN analytics.dim_date d ON d.date_key = l.date_key WHERE d.date_key IS NULL"
        ),
        "fact_loans.account_id": (
            "SELECT COUNT(*) FROM analytics.fact_loans l "
            "LEFT JOIN analytics.dim_account a ON a.account_id = l.account_id WHERE a.account_id IS NULL"
        ),
    }
    for label, sql_text in checks.items():
        orphans = db_cur.execute(sql_text).fetchone()[0]
        assert orphans == 0, f"Found {orphans} orphan rows for {label}"


def test_staging_trans_has_no_null_direction_or_category(db_cur):
    null_dir = db_cur.execute("SELECT COUNT(*) FROM staging.trans WHERE direction IS NULL").fetchone()[0]
    null_cat = db_cur.execute("SELECT COUNT(*) FROM staging.trans WHERE txn_category IS NULL").fetchone()[0]
    assert null_dir == 0, f"Found {null_dir} staging.trans rows with NULL direction"
    assert null_cat == 0, f"Found {null_cat} staging.trans rows with NULL txn_category"


def test_dim_date_covers_all_fact_dates(db_cur):
    dim_lo, dim_hi = db_cur.execute(
        "SELECT MIN(date_key), MAX(date_key) FROM analytics.dim_date"
    ).fetchone()
    for fact_table in ("analytics.fact_transactions", "analytics.fact_loans"):
        lo, hi = db_cur.execute(
            f"SELECT MIN(date_key), MAX(date_key) FROM {fact_table}"
        ).fetchone()
        if lo is not None:
            assert dim_lo <= lo and hi <= dim_hi, (
                f"dim_date [{dim_lo}, {dim_hi}] does not cover {fact_table} [{lo}, {hi}]"
            )
