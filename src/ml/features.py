"""
features.py - leakage-safe features for predicting loan trouble (question P1).

THE RULE: for every loan, a feature may only use information that existed BEFORE the loan date.
  * Transactions count only if trans_date < loan_date (strictly before: there is no time of day, so the same day
    is ambiguous and is excluded).
  * Nothing from the loan's own outcome (status) or from the future ever enters a feature: no later transactions,
    no cards issued after the loan, and never dim_account.has_loan / card_count (they describe the whole period).
  * Known limitation: the district statistics are 1995/1996 figures, so for loans granted in 1993-1994 they were
    published after the loan. They describe a slow-moving local economy, so we accept it and document it.

The function takes plain DataFrames, so the same code runs on data read from PostgreSQL (data_access.py) and in tests.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TROUBLE_STATUSES = ("B", "D")      # B = finished, not paid; D = running, client in debt

LOAN_COLUMNS = ["loan_amount", "duration_months", "monthly_payment"]
BORROWER_COLUMNS = ["owner_age_at_loan", "owner_is_female", "account_age_days", "has_card_before_loan"]
DISTRICT_COLUMNS = ["avg_salary", "unemployment_rate_95", "urban_inhabitants_pct", "entrepreneurs_per_1000"]
BEHAVIOUR_COLUMNS = [
    "n_txn_before", "n_customer_txn_90", "credit_customer_90", "debit_customer_90", "net_flow_customer_90",
    "avg_balance_180", "min_balance_180", "negative_balance_share_180", "balance_last_active_day",
    "penalty_events_before", "payment_to_monthly_credit",
]
FEATURE_COLUMNS = LOAN_COLUMNS + BORROWER_COLUMNS + DISTRICT_COLUMNS + BEHAVIOUR_COLUMNS

# Plain-English names for explanations (used by explain.py and the API).
FEATURE_LABELS = {
    "loan_amount": "loan amount", "duration_months": "loan duration (months)", "monthly_payment": "monthly payment",
    "owner_age_at_loan": "owner's age at loan", "owner_is_female": "owner is female",
    "account_age_days": "account age at loan (days)", "has_card_before_loan": "had a card before the loan",
    "avg_salary": "district average salary", "unemployment_rate_95": "district unemployment rate 1995",
    "urban_inhabitants_pct": "district urban population %", "entrepreneurs_per_1000": "district entrepreneurs per 1000",
    "n_txn_before": "transactions before the loan", "n_customer_txn_90": "customer transactions, 90 days before",
    "credit_customer_90": "money received, 90 days before", "debit_customer_90": "money spent, 90 days before",
    "net_flow_customer_90": "net flow, 90 days before", "avg_balance_180": "average balance, 180 days before",
    "min_balance_180": "lowest balance, 180 days before", "negative_balance_share_180": "share of time overdrawn, 180 days before",
    "balance_last_active_day": "balance on the last active day before the loan",
    "penalty_events_before": "overdraft penalty events before the loan",
    "payment_to_monthly_credit": "monthly payment relative to average monthly income",
}


def build_loan_features(loans, accounts, districts, trans, cards) -> pd.DataFrame:
    """
    loans     : loan_id, account_id, loan_date, loan_amount, duration_months, monthly_payment, status_code
    accounts  : account_id, district_id, opened_date, owner_gender, owner_birth_date
    districts : district_id, avg_salary, unemployment_rate_95, urban_inhabitants_pct, entrepreneurs_per_1000
    trans     : account_id, trans_date, signed_amount, balance_after, txn_category, is_bank_generated
    cards     : account_id, issued_date
    Returns one row per loan: loan_id, loan_date, status_code, is_trouble, and FEATURE_COLUMNS.
    """
    loans, accounts, trans, cards = loans.copy(), accounts.copy(), trans.copy(), cards.copy()
    for frame, column in ((loans, "loan_date"), (accounts, "opened_date"), (accounts, "owner_birth_date"),
                          (trans, "trans_date"), (cards, "issued_date")):
        frame[column] = pd.to_datetime(frame[column])

    base = (loans
            .merge(accounts[["account_id", "district_id", "opened_date", "owner_gender", "owner_birth_date"]],
                   on="account_id", how="left", validate="many_to_one")
            .merge(districts[["district_id"] + DISTRICT_COLUMNS], on="district_id", how="left", validate="many_to_one"))
    if base["district_id"].isna().any() or base["opened_date"].isna().any():
        raise ValueError("Some loans have no matching account or district.")

    base["owner_age_at_loan"] = (base["loan_date"] - base["owner_birth_date"]).dt.days / 365.25
    base["owner_is_female"] = (base["owner_gender"] == "F").astype(int)
    base["account_age_days"] = (base["loan_date"] - base["opened_date"]).dt.days

    cards["account_id"] = cards["account_id"].astype("int64")     # also works when there are no cards at all
    first_card = (cards.groupby("account_id", as_index=False)["issued_date"].min()
                  .rename(columns={"issued_date": "first_card_date"}))
    base = base.merge(first_card, on="account_id", how="left")
    base["has_card_before_loan"] = (base["first_card_date"].notna() & (base["first_card_date"] <= base["loan_date"])).astype(int)

    # Transactions of the accounts that have a loan, grouped once and sorted by date.
    loan_accounts = set(base["account_id"])
    by_account = {account: group.sort_values("trans_date", kind="stable")
                  for account, group in trans[trans["account_id"].isin(loan_accounts)].groupby("account_id")}

    behaviour = []
    for row in base.itertuples(index=False):
        out = dict.fromkeys(BEHAVIOUR_COLUMNS, np.nan)
        out.update(n_txn_before=0, n_customer_txn_90=0, credit_customer_90=0.0, debit_customer_90=0.0,
                   net_flow_customer_90=0.0, penalty_events_before=0)
        t = by_account.get(row.account_id)
        before = t[t["trans_date"] < row.loan_date] if t is not None else None   # STRICTLY before the loan date
        if before is not None and len(before):
            d90 = before[before["trans_date"] >= row.loan_date - pd.Timedelta(days=90)]
            d180 = before[before["trans_date"] >= row.loan_date - pd.Timedelta(days=180)]
            c90 = d90[~d90["is_bank_generated"]]
            c180 = d180[~d180["is_bank_generated"]]
            out["n_txn_before"] = len(before)
            out["n_customer_txn_90"] = len(c90)
            out["credit_customer_90"] = c90.loc[c90["signed_amount"] > 0, "signed_amount"].sum()
            out["debit_customer_90"] = -c90.loc[c90["signed_amount"] < 0, "signed_amount"].sum()
            out["net_flow_customer_90"] = c90["signed_amount"].sum()
            if len(d180):
                out["avg_balance_180"] = d180["balance_after"].mean()
                out["min_balance_180"] = d180["balance_after"].min()
                out["negative_balance_share_180"] = (d180["balance_after"] < 0).mean()
            # Several transactions can share the last day and their order is unknown, so use their mean.
            last_day = before["trans_date"].iloc[-1]
            out["balance_last_active_day"] = before.loc[before["trans_date"] == last_day, "balance_after"].mean()
            out["penalty_events_before"] = int((before["txn_category"] == "penalty_interest").sum())
            monthly_credit = c180.loc[c180["signed_amount"] > 0, "signed_amount"].sum() / 6.0
            out["payment_to_monthly_credit"] = row.monthly_payment / monthly_credit if monthly_credit > 0 else np.nan
        behaviour.append(out)

    features = pd.concat([base.reset_index(drop=True), pd.DataFrame(behaviour)], axis=1)
    features["is_trouble"] = features["status_code"].isin(TROUBLE_STATUSES).astype(int)
    keep = ["loan_id", "loan_date", "status_code", "is_trouble"] + FEATURE_COLUMNS
    return features[keep].sort_values("loan_id").reset_index(drop=True)
