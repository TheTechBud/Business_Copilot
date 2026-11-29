"""inputs.py - the extra queries the statistics need (read-only). Reuses the loan feature table from the ML step."""

from __future__ import annotations

import psycopg

from db_config import DB_SETTINGS, get_password
from ml import data_access
from ml.features import build_loan_features

LOAN_REGION_SQL = """
SELECT l.loan_id, dd.region
FROM analytics.fact_loans l
JOIN analytics.dim_account  a  ON a.account_id   = l.account_id
JOIN analytics.dim_district dd ON dd.district_id = a.district_id
"""
# One row per account: customer-initiated transactions in 1998 (all accounts were open for essentially the whole year).
ACTIVITY_SQL = """
SELECT a.account_id, dd.region,
       COUNT(f.trans_id) FILTER (WHERE NOT c.is_bank_generated) AS customer_txns_1998
FROM analytics.dim_account a
JOIN analytics.dim_district dd ON dd.district_id = a.district_id
LEFT JOIN analytics.fact_transactions f ON f.account_id = a.account_id AND f.date_key BETWEEN 19980101 AND 19981231
LEFT JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
GROUP BY a.account_id, dd.region
"""


def load_stats_inputs(password: str | None = None):
    """Return (loan features with a region column, per-account 1998 activity)."""
    password = password or get_password()
    frames = data_access.load_frames(password)
    features = build_loan_features(*frames)
    with psycopg.connect(password=password, **DB_SETTINGS) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            regions = data_access._frame(cur, LOAN_REGION_SQL)
            activity = data_access._frame(cur, ACTIVITY_SQL)
    features = features.merge(regions, on="loan_id", how="left", validate="one_to_one")
    return features, activity
