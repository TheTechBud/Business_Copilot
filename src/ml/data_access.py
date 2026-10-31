"""data_access.py - read the model inputs from PostgreSQL and write the scores back. Reads are read-only."""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from db_config import DB_SETTINGS, SQL_DIR, get_password

LOANS_SQL = """
SELECT l.loan_id, l.account_id, d.full_date AS loan_date, l.loan_amount, l.duration_months,
       l.monthly_payment, l.status_code
FROM analytics.fact_loans l
JOIN analytics.dim_date d ON d.date_key = l.date_key
ORDER BY l.loan_id
"""
ACCOUNTS_SQL = """
SELECT account_id, district_id, opened_date, owner_gender, owner_birth_date
FROM analytics.dim_account
"""
DISTRICTS_SQL = """
SELECT district_id, avg_salary, unemployment_rate_95, urban_inhabitants_pct, entrepreneurs_per_1000
FROM analytics.dim_district
"""
# Only the accounts that have a loan: far fewer rows than the whole fact table.
TRANS_SQL = """
SELECT f.account_id, d.full_date AS trans_date, f.signed_amount, f.balance_after,
       f.txn_category, c.is_bank_generated
FROM analytics.fact_transactions f
JOIN analytics.dim_date d ON d.date_key = f.date_key
JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
WHERE f.account_id IN (SELECT account_id FROM analytics.fact_loans)
"""
# Card issue dates are needed ("had a card BEFORE the loan"), so this one comes from staging.
CARDS_SQL = """
SELECT d.account_id, c.issued_date
FROM staging.card c
JOIN staging.disp d ON d.disp_id = c.disp_id
"""


def _frame(cur, query: str) -> pd.DataFrame:
    cur.execute(query)
    frame = pd.DataFrame(cur.fetchall(), columns=[column.name for column in cur.description])
    for column in frame.columns:                      # PostgreSQL NUMERIC arrives as Decimal: make it float
        values = frame[column].dropna()
        if len(values) and values.map(type).eq(Decimal).all():
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def load_frames(password: str | None = None):
    """Return (loans, accounts, districts, trans, cards) in a read-only transaction."""
    password = password or get_password()
    with psycopg.connect(password=password, **DB_SETTINGS) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            return tuple(_frame(cur, q) for q in (LOANS_SQL, ACCOUNTS_SQL, DISTRICTS_SQL, TRANS_SQL, CARDS_SQL))


def write_scores(scores: pd.DataFrame, model_name: str, password: str | None = None) -> int:
    """
    Replace the contents of ml.loan_risk_scores (the table is ours: it only holds model output) in ONE transaction.
    scores needs: loan_id, risk_score, risk_rank, risk_band, top_factors (a list of dicts).
    """
    password = password or get_password()
    rows = [(int(r.loan_id), round(float(r.risk_score), 4), int(r.risk_rank), str(r.risk_band),
             Jsonb(r.top_factors), model_name) for r in scores.itertuples(index=False)]
    with psycopg.connect(password=password, **DB_SETTINGS) as conn:
        with conn.cursor() as cur:
            cur.execute((SQL_DIR / "09_create_ml_schema.sql").read_text(encoding="utf-8"))
            cur.execute("TRUNCATE ml.loan_risk_scores")
            cur.executemany(
                "INSERT INTO ml.loan_risk_scores (loan_id, risk_score, risk_rank, risk_band, top_factors, model_name) "
                "VALUES (%s, %s, %s, %s, %s, %s)", rows)
            count = cur.execute("SELECT COUNT(*) FROM ml.loan_risk_scores").fetchone()[0]
            if count != len(rows):
                raise RuntimeError(f"Wrote {len(rows)} rows but the table has {count}. Rolling back.")
    return count
