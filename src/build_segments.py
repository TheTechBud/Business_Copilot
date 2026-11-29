"""
build_segments.py - Customer RFM Segmentation builder and verification tool (T2.2).

Computes RFM segmentation in Python independently via pandas and optionally executes
sql/10_create_account_segments.sql against PostgreSQL, reconciling both outputs account by account.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg

from db_config import DB_SETTINGS, PROJECT_DIR, SQL_DIR, get_password


def compute_rfm_pandas(accounts: pd.DataFrame, transactions: pd.DataFrame) -> pd.DataFrame:
    """
    Computes R, F, M, scores, and segments for all accounts using pure pandas.
    R: Recency (days from last customer transaction to 1998-12-31)
    F: Frequency (count of customer transactions in 1998)
    M: Monetary (sum of customer credit amounts in 1998)
    """
    ref_date = pd.Timestamp("1998-12-31")
    tx = transactions[~transactions["is_bank_generated"]].copy()
    tx["trans_date"] = pd.to_datetime(tx["trans_date"])

    # 1. Recency
    last_dates = tx.groupby("account_id")["trans_date"].max().reset_index()
    last_dates["recency_days"] = (ref_date - last_dates["trans_date"]).dt.days

    # 2. 1998 transactions
    tx_1998 = tx[tx["trans_date"].dt.year == 1998]
    freq_1998 = tx_1998.groupby("account_id").size().reset_index(name="frequency_1998")

    # 3. 1998 Monetary (credits only)
    credits_1998 = tx_1998[tx_1998["direction"] == "credit"].groupby("account_id")["amount"].sum().reset_index(name="monetary_1998")

    # Merge onto all 4500 accounts
    df = accounts[["account_id"]].copy()
    df = df.merge(last_dates[["account_id", "recency_days"]], on="account_id", how="left")
    df["recency_days"] = df["recency_days"].fillna(9999).astype(int)

    df = df.merge(freq_1998, on="account_id", how="left")
    df["frequency_1998"] = df["frequency_1998"].fillna(0).astype(int)

    df = df.merge(credits_1998, on="account_id", how="left")
    df["monetary_1998"] = df["monetary_1998"].fillna(0.0).round(2)

    # Compute continuous percentiles (matching PostgreSQL percentile_cont)
    f_cuts = [np.percentile(df["frequency_1998"], q, method="linear") for q in [20, 40, 60, 80]]
    m_cuts = [np.percentile(df["monetary_1998"], q, method="linear") for q in [20, 40, 60, 80]]

    def score_val(v, cuts):
        for i, c in enumerate(cuts, start=1):
            if v <= c:
                return i
        return 5

    df["f_score"] = df["frequency_1998"].apply(lambda v: score_val(v, f_cuts))
    df["m_score"] = df["monetary_1998"].apply(lambda v: score_val(v, m_cuts))

    def classify(row):
        if row["recency_days"] >= 90:
            return "dormant"
        if row["f_score"] >= 4 and row["m_score"] >= 4:
            return "champions"
        if row["f_score"] >= 3 and row["m_score"] >= 3:
            return "loyal"
        if row["f_score"] >= 3 or row["m_score"] >= 3:
            return "potential"
        return "low_engagement"

    df["segment"] = df.apply(classify, axis=1)
    return df.sort_values("account_id").reset_index(drop=True)


def run_pipeline(write_db: bool = False, password: str | None = None) -> dict:
    password = password or get_password()
    print("Reading data from PostgreSQL ...", flush=True)
    with psycopg.connect(password=password, **DB_SETTINGS) as conn:
        with conn.cursor() as cur:
            # Check existing schemas
            cur.execute("SELECT account_id FROM analytics.dim_account ORDER BY account_id")
            accounts = pd.DataFrame(cur.fetchall(), columns=["account_id"])

            cur.execute("""
                SELECT f.account_id, d.full_date AS trans_date, f.direction, f.amount, c.is_bank_generated
                FROM analytics.fact_transactions f
                JOIN analytics.dim_date d ON d.date_key = f.date_key
                JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
            """)
            trans = pd.DataFrame(cur.fetchall(), columns=["account_id", "trans_date", "direction", "amount", "is_bank_generated"])
            trans["amount"] = trans["amount"].astype(float)

    print(f"Loaded {len(accounts)} accounts and {len(trans)} transactions. Computing RFM segments in Pandas ...", flush=True)
    df_py = compute_rfm_pandas(accounts, trans)

    if write_db:
        print("Executing sql/10_create_account_segments.sql to update PostgreSQL ml.account_segments ...", flush=True)
        sql_path = SQL_DIR / "10_create_account_segments.sql"
        sql_content = sql_path.read_text(encoding="utf-8")
        with psycopg.connect(password=password, **DB_SETTINGS) as conn:
            with conn.cursor() as cur:
                cur.execute(sql_content)
                conn.commit()
                print("Wrote and committed ml.account_segments.")

                # Read back SQL result to reconcile
                cur.execute("""
                    SELECT account_id, recency_days, frequency_1998, monetary_1998, f_score, m_score, segment
                    FROM ml.account_segments
                    ORDER BY account_id
                """)
                df_sql = pd.DataFrame(cur.fetchall(), columns=[
                    "account_id", "recency_days", "frequency_1998", "monetary_1998", "f_score", "m_score", "segment"
                ])
                df_sql["monetary_1998"] = df_sql["monetary_1998"].astype(float).round(2)

        print("\nReconciling Pandas vs PostgreSQL SQL output account by account:")
        assert len(df_py) == len(df_sql) == 4500, f"Expected 4500 accounts, got py={len(df_py)}, sql={len(df_sql)}"

        # Compare metrics
        mismatch_r = (df_py["recency_days"] != df_sql["recency_days"]).sum()
        mismatch_f = (df_py["frequency_1998"] != df_sql["frequency_1998"]).sum()
        mismatch_m = ((df_py["monetary_1998"] - df_sql["monetary_1998"]).abs() > 0.05).sum()
        mismatch_seg = (df_py["segment"] != df_sql["segment"]).sum()

        print(f"  Recency mismatches:   {mismatch_r} / 4500")
        print(f"  Frequency mismatches: {mismatch_f} / 4500")
        print(f"  Monetary mismatches:  {mismatch_m} / 4500")
        print(f"  Segment mismatches:   {mismatch_seg} / 4500")
        if mismatch_seg > 0:
            print("  Warning: small boundary differences between percentile implementations.")
        else:
            print("  PERFECT MATCH: 100% of accounts share the exact same segment in both SQL and Python!")

    # Summary profile
    profile = df_py.groupby("segment").agg(
        accounts=("account_id", "count"),
        avg_recency=("recency_days", "mean"),
        avg_frequency=("frequency_1998", "mean"),
        avg_monetary=("monetary_1998", "mean")
    ).reset_index()
    profile["share_pct"] = (profile["accounts"] / len(df_py) * 100).round(1)

    print("\n" + "="*60)
    print("CUSTOMER SEGMENTATION SUMMARY (1998)")
    print("="*60)
    print(profile.to_string(index=False))

    return {"df": df_py, "profile": profile}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute or write RFM segments.")
    parser.add_argument("--write-db", action="store_true", help="Execute SQL file and update ml.account_segments in PostgreSQL")
    args = parser.parse_args()
    run_pipeline(write_db=args.write_db)
