"""Unit tests for RFM customer segmentation logic (no database needed)."""

import pandas as pd
import pytest

from build_segments import compute_rfm_pandas


def test_rfm_dormant_rule_for_silent_accounts():
    accounts = pd.DataFrame({"account_id": [1, 2, 3]})
    # Account 1: last transaction 120 days ago (dormant)
    # Account 2: last transaction on reference date 1998-12-31 (active)
    # Account 3: no transactions at all (dormant/9999 days)
    transactions = pd.DataFrame({
        "account_id": [1, 2],
        "trans_date": ["1998-08-01", "1998-12-31"],
        "direction": ["credit", "credit"],
        "amount": [5000.0, 5000.0],
        "is_bank_generated": [False, False],
    })

    res = compute_rfm_pandas(accounts, transactions)
    assert len(res) == 3
    dormants = res[res["segment"] == "dormant"]["account_id"].tolist()
    assert 1 in dormants
    assert 3 in dormants
    assert 2 not in dormants


def test_bank_generated_transactions_excluded_from_rfm():
    accounts = pd.DataFrame({"account_id": [1]})
    # Only bank-generated transactions
    transactions = pd.DataFrame({
        "account_id": [1, 1],
        "trans_date": ["1998-12-31", "1998-12-30"],
        "direction": ["credit", "debit"],
        "amount": [100.0, 50.0],
        "is_bank_generated": [True, True],
    })
    res = compute_rfm_pandas(accounts, transactions)
    row = res.iloc[0]
    assert row["frequency_1998"] == 0
    assert row["monetary_1998"] == 0.0
    assert row["recency_days"] == 9999
    assert row["segment"] == "dormant"


def test_rfm_scores_bounded_between_1_and_5():
    accounts = pd.DataFrame({"account_id": list(range(1, 101))})
    # Synthetic transactions with varying frequencies and amounts
    data = []
    for acc in range(1, 101):
        for _ in range(acc % 10):
            data.append({
                "account_id": acc,
                "trans_date": "1998-12-01",
                "direction": "credit",
                "amount": float(acc * 100),
                "is_bank_generated": False,
            })
    transactions = pd.DataFrame(data)
    res = compute_rfm_pandas(accounts, transactions)

    assert res["f_score"].between(1, 5).all()
    assert res["m_score"].between(1, 5).all()
    assert set(res["segment"]).issubset({"dormant", "champions", "loyal", "potential", "low_engagement"})
