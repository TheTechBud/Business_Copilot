"""
analytics_service.py - Business logic & parameterised SQL for analytics endpoints (T3.3).
Returns plain Python dictionaries without importing FastAPI.
"""

from typing import Any, Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.errors import BadRequestError


METRIC_ALLOWLIST = {
    "customer_transactions": "COUNT(*) FILTER (WHERE NOT c.is_bank_generated)",
    "active_accounts": "COUNT(DISTINCT f.account_id) FILTER (WHERE NOT c.is_bank_generated)",
    "net_flow": "COALESCE(SUM(f.signed_amount), 0)",
    "credits": "COALESCE(SUM(f.amount) FILTER (WHERE f.direction = 'credit'), 0)",
    "debits": "COALESCE(SUM(f.amount) FILTER (WHERE f.direction = 'debit'), 0)",
    "fee_income": "COALESCE(SUM(f.amount) FILTER (WHERE f.txn_category IN ('statement_fee', 'penalty_interest')), 0)",
}

GRAIN_ALLOWLIST = {
    "year": "CAST(d.year AS TEXT)",
    "month": "d.year_month"
}

VALID_REGIONS = {
    "Prague", "central Bohemia", "south Bohemia", "west Bohemia",
    "north Bohemia", "east Bohemia", "south Moravia", "north Moravia"
}


def get_summary(conn: Connection, year: Optional[int] = None, region: Optional[str] = None) -> Dict[str, Any]:
    """Serves GET /analytics/summary (D1, D2, D4) and Copilot intents I1, I5, I6, I7."""
    if region is not None and region not in VALID_REGIONS:
        raise BadRequestError(f"Invalid region specified. Allowed regions: {sorted(list(VALID_REGIONS))}")
    sql_activity = text("""
        SELECT COUNT(*) FILTER (WHERE NOT c.is_bank_generated)                     AS customer_transactions,
               COUNT(DISTINCT f.account_id) FILTER (WHERE NOT c.is_bank_generated) AS active_accounts,
               COALESCE(SUM(f.amount) FILTER (WHERE f.direction = 'credit'), 0)    AS credits,
               COALESCE(SUM(f.amount) FILTER (WHERE f.direction = 'debit'), 0)     AS debits,
               COALESCE(SUM(f.signed_amount), 0)                                   AS net_flow,
               COALESCE(SUM(f.amount) FILTER (WHERE f.txn_category IN ('statement_fee', 'penalty_interest')), 0) AS fee_income,
               COALESCE(SUM(f.amount) FILTER (WHERE f.txn_category = 'interest_credit'), 0) AS interest_paid
        FROM analytics.fact_transactions f
        JOIN analytics.dim_date         d  ON d.date_key     = f.date_key
        JOIN analytics.dim_txn_category c  ON c.txn_category = f.txn_category
        JOIN analytics.dim_account      a  ON a.account_id   = f.account_id
        JOIN analytics.dim_district     dd ON dd.district_id = a.district_id
        WHERE (CAST(:year AS INTEGER) IS NULL OR d.year = CAST(:year AS INTEGER))
          AND (CAST(:region AS TEXT)  IS NULL OR dd.region = CAST(:region AS TEXT));
    """)

    sql_accounts_open = text("""
        SELECT COUNT(*) AS accounts_open
        FROM analytics.dim_account a
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        WHERE (CAST(:year AS INTEGER) IS NULL OR a.opened_date <= make_date(CAST(:year AS INTEGER), 12, 31))
          AND (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT));
    """)

    sql_loans = text("""
        SELECT COUNT(*) AS loans,
               COALESCE(SUM(l.loan_amount), 0) AS loan_amount_issued,
               COUNT(*) FILTER (WHERE l.status_code IN ('B', 'D')) AS loans_in_trouble
        FROM analytics.fact_loans l
        JOIN analytics.dim_date     d  ON d.date_key     = l.date_key
        JOIN analytics.dim_account  a  ON a.account_id   = l.account_id
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        WHERE (CAST(:year AS INTEGER) IS NULL OR d.year = CAST(:year AS INTEGER))
          AND (CAST(:region AS TEXT)  IS NULL OR dd.region = CAST(:region AS TEXT));
    """)

    params = {"year": year, "region": region}
    act_row = conn.execute(sql_activity, params).mappings().one()
    acc_row = conn.execute(sql_accounts_open, params).mappings().one()
    loan_row = conn.execute(sql_loans, params).mappings().one()

    customer_txns = int(act_row["customer_transactions"])
    active_accounts = int(act_row["active_accounts"])
    txns_per_active = round(customer_txns / active_accounts, 1) if active_accounts > 0 else 0.0

    return {
        "kind": "fact",
        "period": {"year": year, "region": region},
        "accounts_open": int(acc_row["accounts_open"]),
        "active_accounts": active_accounts,
        "customer_transactions": customer_txns,
        "txns_per_active_account": txns_per_active,
        "net_flow": round(float(act_row["net_flow"]), 2),
        "fee_income": round(float(act_row["fee_income"]), 2),
        "interest_paid_to_customers": round(float(act_row["interest_paid"]), 2),
        "loans": int(loan_row["loans"]),
        "loan_amount_issued": round(float(loan_row["loan_amount_issued"]), 2),
        "loans_in_trouble": int(loan_row["loans_in_trouble"]),
    }


def get_timeseries(
    conn: Connection,
    metric: str,
    grain: str = "year",
    year_from: int = 1993,
    year_to: int = 1998,
    region: Optional[str] = None
) -> Dict[str, Any]:
    """Serves GET /analytics/timeseries (D1, G1) and Copilot intent I2."""
    if metric not in METRIC_ALLOWLIST:
        raise BadRequestError(f"Unsupported metric '{metric}'. Allowed: {list(METRIC_ALLOWLIST.keys())}")
    if grain not in GRAIN_ALLOWLIST:
        raise BadRequestError(f"Unsupported grain '{grain}'. Allowed: {list(GRAIN_ALLOWLIST.keys())}")
    if region is not None and region not in VALID_REGIONS:
        raise BadRequestError(f"Invalid region specified. Allowed regions: {sorted(list(VALID_REGIONS))}")

    metric_expr = METRIC_ALLOWLIST[metric]
    period_expr = GRAIN_ALLOWLIST[grain]

    query_str = f"""
        SELECT {period_expr} AS period, {metric_expr} AS value
        FROM analytics.fact_transactions f
        JOIN analytics.dim_date d ON d.date_key = f.date_key
        JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
        JOIN analytics.dim_account a ON a.account_id = f.account_id
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        WHERE d.year BETWEEN :year_from AND :year_to
          AND (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT))
        GROUP BY 1
        ORDER BY 1;
    """

    rows = conn.execute(
        text(query_str),
        {"year_from": year_from, "year_to": year_to, "region": region}
    ).mappings().all()

    points = []
    for r in rows:
        points.append({
            "period": str(r["period"]),
            "value": round(float(r["value"]), 2) if isinstance(r["value"], (int, float)) else float(r["value"] or 0)
        })

    return {
        "kind": "fact",
        "metric": metric,
        "grain": grain,
        "data": points
    }


def get_categories(conn: Connection, year: Optional[int] = None) -> Dict[str, Any]:
    """Serves GET /analytics/categories (D2) and Copilot intent I3."""
    sql = text("""
        SELECT f.txn_category, c.category_group, c.is_bank_generated,
               COUNT(*) AS transactions,
               SUM(f.amount) AS total_amount,
               ROUND(100.0 * COUNT(*)      / SUM(COUNT(*))      OVER (), 1) AS pct_of_transactions,
               ROUND(100.0 * SUM(f.amount) / SUM(SUM(f.amount)) OVER (), 1) AS pct_of_value
        FROM analytics.fact_transactions f
        JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
        JOIN analytics.dim_date d ON d.date_key = f.date_key
        WHERE CAST(:year AS INTEGER) IS NULL OR d.year = CAST(:year AS INTEGER)
        GROUP BY f.txn_category, c.category_group, c.is_bank_generated
        ORDER BY total_amount DESC;
    """)

    rows = conn.execute(sql, {"year": year}).mappings().all()
    categories = []
    for r in rows:
        categories.append({
            "category_code": str(r["txn_category"]),
            "category_name": str(r["txn_category"]).replace("_", " ").title(),
            "group_name": str(r["category_group"]),
            "is_bank_generated": bool(r["is_bank_generated"]),
            "transactions": int(r["transactions"]),
            "total_amount": round(float(r["total_amount"]), 2),
            "share_transactions_pct": float(r["pct_of_transactions"]),
            "share_amount_pct": float(r["pct_of_value"])
        })

    return {
        "kind": "fact",
        "year": year,
        "categories": categories
    }


def get_regions(conn: Connection, year: Optional[int] = None) -> Dict[str, Any]:
    """Serves GET /analytics/regions (D3, R1) and Copilot intents I4, I8."""
    sql = text("""
        WITH acc AS (
          SELECT dd.region, COUNT(*) AS accounts
          FROM analytics.dim_account a JOIN analytics.dim_district dd ON dd.district_id = a.district_id
          GROUP BY dd.region),
        act AS (
          SELECT dd.region,
                 COUNT(*) FILTER (WHERE NOT c.is_bank_generated) AS customer_transactions,
                 SUM(f.signed_amount) AS net_flow
          FROM analytics.fact_transactions f
          JOIN analytics.dim_date d ON d.date_key = f.date_key
          JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
          JOIN analytics.dim_account a ON a.account_id = f.account_id
          JOIN analytics.dim_district dd ON dd.district_id = a.district_id
          WHERE CAST(:year AS INTEGER) IS NULL OR d.year = CAST(:year AS INTEGER)
          GROUP BY dd.region),
        ln AS (
          SELECT dd.region, COUNT(*) AS loans, SUM(l.loan_amount) AS loan_amount,
                 COALESCE(SUM(l.loan_amount) FILTER (WHERE l.status_code IN ('B', 'D')), 0) AS amount_in_trouble
          FROM analytics.fact_loans l
          JOIN analytics.dim_date d ON d.date_key = l.date_key
          JOIN analytics.dim_account a ON a.account_id = l.account_id
          JOIN analytics.dim_district dd ON dd.district_id = a.district_id
          WHERE CAST(:year AS INTEGER) IS NULL OR d.year = CAST(:year AS INTEGER)
          GROUP BY dd.region)
        SELECT acc.region, acc.accounts, act.customer_transactions,
               ROUND(act.customer_transactions::NUMERIC / acc.accounts, 1) AS txns_per_account,
               act.net_flow, COALESCE(ln.loans, 0) AS loans,
               COALESCE(ln.loan_amount, 0) AS loan_amount,
               COALESCE(ln.amount_in_trouble, 0) AS amount_in_trouble
        FROM acc JOIN act USING (region) LEFT JOIN ln USING (region)
        ORDER BY acc.accounts DESC;
    """)

    rows = conn.execute(sql, {"year": year}).mappings().all()
    regions = []
    for r in rows:
        regions.append({
            "region_name": str(r["region"]),
            "accounts": int(r["accounts"]),
            "customer_transactions": int(r["customer_transactions"]),
            "txns_per_account": float(r["txns_per_account"]),
            "net_flow": round(float(r["net_flow"]), 2),
            "loans": int(r["loans"]),
            "loan_amount": round(float(r["loan_amount"]), 2),
            "amount_in_trouble": round(float(r["amount_in_trouble"]), 2)
        })

    return {
        "kind": "fact",
        "year": year,
        "regions": regions
    }
