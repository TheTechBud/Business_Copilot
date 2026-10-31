"""
Leakage and feature tests for the loan-trouble model. They need no database and no data files.

The most important test: changing the FUTURE (transactions on or after the loan date, later cards, the loan's own
status) must not change a single feature.
"""

import joblib
import numpy as np
import pandas as pd
import pytest

from db_config import PROJECT_DIR
from ml.explain import top_factors
from ml.features import FEATURE_COLUMNS, build_loan_features

LOAN_DATE = "1996-06-01"


def make_frames(extra_trans=None, status="A", card_issued=None):
    loans = pd.DataFrame({"loan_id": [1], "account_id": [10], "loan_date": [LOAN_DATE], "loan_amount": [100000.0],
                          "duration_months": [24], "monthly_payment": [4500.0], "status_code": [status]})
    accounts = pd.DataFrame({"account_id": [10], "district_id": [1], "opened_date": ["1995-01-01"],
                             "owner_gender": ["F"], "owner_birth_date": ["1960-01-01"]})
    districts = pd.DataFrame({"district_id": [1], "avg_salary": [9000.0], "unemployment_rate_95": [3.0],
                              "urban_inhabitants_pct": [60.0], "entrepreneurs_per_1000": [110.0]})
    dates = pd.date_range("1996-01-05", "1996-05-30", freq="7D")
    trans = pd.DataFrame({"account_id": 10, "trans_date": dates,
                          "signed_amount": np.where(np.arange(len(dates)) % 2 == 0, 1000.0, -800.0),
                          "balance_after": 5000.0 + np.arange(len(dates)) * 10.0,
                          "txn_category": "cash_deposit", "is_bank_generated": False})
    if extra_trans is not None:
        trans = pd.concat([trans, extra_trans], ignore_index=True)
    cards = pd.DataFrame({"account_id": [10] if card_issued else [], "issued_date": [card_issued] if card_issued else []})
    return loans, accounts, districts, trans, cards


def features_of(**kwargs):
    return build_loan_features(*make_frames(**kwargs))


def test_future_and_same_day_transactions_do_not_change_features():
    extra = pd.DataFrame({"account_id": 10, "trans_date": [LOAN_DATE, "1996-07-15", "1997-01-01"],
                          "signed_amount": [-9e6, 9e6, -9e6], "balance_after": [-999999.0, 999999.0, -999999.0],
                          "txn_category": ["penalty_interest"] * 3, "is_bank_generated": [True, False, False]})
    pd.testing.assert_frame_equal(features_of()[FEATURE_COLUMNS], features_of(extra_trans=extra)[FEATURE_COLUMNS])


def test_loan_status_never_leaks_into_features():
    a, b = features_of(status="A"), features_of(status="D")
    pd.testing.assert_frame_equal(a[FEATURE_COLUMNS], b[FEATURE_COLUMNS])
    assert a["is_trouble"].iloc[0] == 0 and b["is_trouble"].iloc[0] == 1


def test_cards_issued_after_the_loan_are_ignored():
    assert features_of(card_issued="1996-08-01")["has_card_before_loan"].iloc[0] == 0
    assert features_of(card_issued="1996-01-01")["has_card_before_loan"].iloc[0] == 1


def test_trouble_label_is_status_b_or_d():
    loans, accounts, districts, trans, cards = make_frames()
    loans = pd.concat([loans.assign(loan_id=i, status_code=s) for i, s in enumerate("ABCD", start=1)], ignore_index=True)
    labels = build_loan_features(loans, accounts, districts, trans, cards).set_index("status_code")["is_trouble"]
    assert labels.to_dict() == {"A": 0, "B": 1, "C": 0, "D": 1}


def test_whole_period_columns_are_not_features():
    forbidden = {"has_loan", "card_count", "status_code", "status_desc", "is_finished", "is_trouble", "loan_id"}
    assert not forbidden & set(FEATURE_COLUMNS)
    assert len(FEATURE_COLUMNS) == len(set(FEATURE_COLUMNS))


def test_explanations_list_only_features_that_raise_risk():
    from sklearn.ensemble import GradientBoostingClassifier
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(300, 3)), columns=["min_balance_180", "loan_amount", "monthly_payment"])
    y = (X["min_balance_180"] < -0.5).astype(int).to_numpy()
    model = GradientBoostingClassifier(n_estimators=40, max_depth=2, random_state=0).fit(X, y)
    factors = top_factors(model, X.head(20), X.median(), top_n=3)
    assert len(factors) == 20
    assert all(len(f) <= 3 and all(item["effect"] > 0 for item in f) for f in factors)
    risky = X.index[X["min_balance_180"] < -1.5][0]
    assert factors[risky][0]["feature"] == "min_balance_180"


def test_saved_model_loads_and_scores():
    path = PROJECT_DIR / "models" / "loan_risk_model.joblib"
    if not path.exists():
        pytest.skip("train the model first: python src\\train_loan_risk.py")
    bundle = joblib.load(path)
    assert list(bundle["features"]) == FEATURE_COLUMNS
    row = pd.DataFrame([bundle["reference_median"]])[bundle["features"]]
    probability = bundle["model"].predict_proba(row)
    assert probability.shape == (1, 2) and 0.0 <= probability[0, 1] <= 1.0
