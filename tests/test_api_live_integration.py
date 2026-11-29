"""
test_api_live_integration.py - Live integration tests against PostgreSQL verifying all Golden Values (T3.3 - T3.5).
Asserts that the FastAPI backend reproduces every single golden value from Master Plan §8 and §18.13.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import ping_db


@pytest.fixture(scope="module")
def live_client():
    if not ping_db():
        pytest.skip("Live PostgreSQL database is not reachable. Skipping live integration tests.")
    with TestClient(app) as client:
        yield client


# --------------------------------------------------------------------------
# 1. Analytics Summary Golden Values (§18.13)
# --------------------------------------------------------------------------

def test_summary_all_time_golden_values(live_client):
    res = live_client.get("/analytics/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["customer_transactions"] == 715797
    assert data["net_flow"] == 197151288.70
    assert data["fee_income"] == 2724081.50
    assert data["loans"] == 682
    assert data["loan_amount_issued"] == 103261740.00
    assert data["loans_in_trouble"] == 76


def test_summary_1998_golden_values(live_client):
    res = live_client.get("/analytics/summary?year=1998")
    assert res.status_code == 200
    data = res.json()
    assert data["accounts_open"] == 4500
    assert data["active_accounts"] == 4492
    assert data["customer_transactions"] == 219524
    assert data["txns_per_active_account"] == 48.9
    assert data["net_flow"] == 27145207.10
    assert data["fee_income"] == 842820.40
    assert data["interest_paid_to_customers"] == 8684858.20


# --------------------------------------------------------------------------
# 2. Timeseries Golden Values (§18.13)
# --------------------------------------------------------------------------

def test_timeseries_customer_transactions_yearly(live_client):
    res = live_client.get("/analytics/timeseries?metric=customer_transactions&grain=year")
    assert res.status_code == 200
    data = res.json()
    expected = [
        {"period": "1993", "value": 19209.0},
        {"period": "1994", "value": 61794.0},
        {"period": "1995", "value": 90155.0},
        {"period": "1996", "value": 133052.0},
        {"period": "1997", "value": 192063.0},
        {"period": "1998", "value": 219524.0},
    ]
    assert data["data"] == expected


# --------------------------------------------------------------------------
# 3. Categories & Regions Golden Values (§18.13)
# --------------------------------------------------------------------------

def test_categories_breakdown(live_client):
    res = live_client.get("/analytics/categories")
    assert res.status_code == 200
    cats = res.json()["categories"]
    assert len(cats) == 12

    # Verify cash_deposit top category
    top = cats[0]
    assert top["category_code"] == "cash_deposit"
    assert top["transactions"] == 156743
    assert top["total_amount"] == 2418521782.00
    assert top["share_transactions_pct"] == 14.8
    assert top["share_amount_pct"] == 38.6


def test_regions_1998_net_flow(live_client):
    res = live_client.get("/analytics/regions?year=1998")
    assert res.status_code == 200
    regions = {r["region_name"]: r for r in res.json()["regions"]}
    assert len(regions) == 8

    # North Moravia 1998 net flow equals 4,467,785.80 (Section 8.5)
    assert regions["north Moravia"]["net_flow"] == 4467785.80
    assert regions["south Moravia"]["net_flow"] == 4506485.90
    assert regions["Prague"]["net_flow"] == 3525059.60


# --------------------------------------------------------------------------
# 4. Accounts & Loans Golden Values (§18.13)
# --------------------------------------------------------------------------

def test_accounts_counts(live_client):
    res_all = live_client.get("/accounts?limit=1")
    assert res_all.status_code == 200
    assert res_all.json()["total"] == 4500

    res_female = live_client.get("/accounts?owner_gender=F&limit=1")
    assert res_female.status_code == 200
    assert res_female.json()["total"] == 2208


def test_loans_counts(live_client):
    res_all = live_client.get("/loans?limit=1")
    assert res_all.status_code == 200
    assert res_all.json()["total"] == 682

    res_d = live_client.get("/loans?status=D&limit=1")
    assert res_d.status_code == 200
    assert res_d.json()["total"] == 45

    res_b = live_client.get("/loans?status=B&limit=1")
    assert res_b.status_code == 200
    assert res_b.json()["total"] == 31


def test_prediction_bands_counts(live_client):
    res = live_client.get("/predictions/bands")
    assert res.status_code == 200
    bands = {b["band"]: b for b in res.json()["bands"]}
    assert bands["high"]["loans"] == 136
    assert bands["medium"]["loans"] == 205
    assert bands["low"]["loans"] == 341
