"""
accounts_service.py - Business logic & parameterised SQL for accounts & transactions (T3.5).
Returns plain Python dictionaries without importing FastAPI.
"""

from typing import Any, Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.errors import NotFoundError, BadRequestError

SORT_ALLOWLIST = {
    "account_id": "a.account_id ASC",
    "opened_date": "a.opened_date ASC",
    "opened_date_desc": "a.opened_date DESC",
}


VALID_REGIONS = {
    "Prague", "central Bohemia", "south Bohemia", "west Bohemia",
    "north Bohemia", "east Bohemia", "south Moravia", "north Moravia"
}


def list_accounts(
    conn: Connection,
    region: Optional[str] = None,
    owner_gender: Optional[str] = None,
    has_loan: Optional[bool] = None,
    sort: str = "account_id",
    limit: int = 50,
    offset: int = 0
) -> Dict[str, Any]:
    """Serves GET /accounts (D3)."""
    if sort not in SORT_ALLOWLIST:
        raise BadRequestError(f"Unsupported sort '{sort}'. Allowed: {list(SORT_ALLOWLIST.keys())}")
    if region is not None and region not in VALID_REGIONS:
        raise BadRequestError(f"Invalid region specified. Allowed regions: {sorted(list(VALID_REGIONS))}")

    order_by_clause = SORT_ALLOWLIST[sort]

    # Total count query
    sql_count = text("""
        SELECT COUNT(*) AS total
        FROM analytics.dim_account a
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        WHERE (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT))
          AND (CAST(:gender AS TEXT) IS NULL OR a.owner_gender = CAST(:gender AS TEXT))
          AND (CAST(:has_loan AS BOOLEAN) IS NULL OR a.has_loan = CAST(:has_loan AS BOOLEAN));
    """)

    # Data query
    sql_data = text(f"""
        SELECT a.account_id, a.district_id, dd.district_name, dd.region AS region_name,
               CAST(a.opened_date AS TEXT) AS opened_date,
               a.owner_gender, a.has_loan, s.segment
        FROM analytics.dim_account a
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        LEFT JOIN ml.account_segments s ON s.account_id = a.account_id
        WHERE (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT))
          AND (CAST(:gender AS TEXT) IS NULL OR a.owner_gender = CAST(:gender AS TEXT))
          AND (CAST(:has_loan AS BOOLEAN) IS NULL OR a.has_loan = CAST(:has_loan AS BOOLEAN))
        ORDER BY {order_by_clause}
        LIMIT :limit OFFSET :offset;
    """)

    params = {
        "region": region,
        "gender": owner_gender,
        "has_loan": has_loan,
        "limit": limit,
        "offset": offset
    }

    total = int(conn.execute(sql_count, params).scalar() or 0)
    rows = conn.execute(sql_data, params).mappings().all()

    items = []
    for r in rows:
        items.append({
            "account_id": int(r["account_id"]),
            "district_id": int(r["district_id"]),
            "district_name": str(r["district_name"]),
            "region_name": str(r["region_name"]),
            "opened_date": str(r["opened_date"]),
            "owner_gender": str(r["owner_gender"]),
            "has_loan": bool(r["has_loan"]),
            "segment": str(r["segment"]) if r["segment"] else None
        })

    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "total": total,
        "has_more": (offset + len(items)) < total
    }


def get_account(conn: Connection, account_id: int) -> Dict[str, Any]:
    """Serves GET /accounts/{account_id} (G3, R1)."""
    # 1. Profile information
    sql_profile = text("""
        SELECT a.account_id, a.district_id, dd.district_name, dd.region AS region_name,
               CAST(a.opened_date AS TEXT) AS opened_date, a.statement_frequency AS frequency,
               a.owner_client_id, a.owner_gender, CAST(a.owner_birth_date AS TEXT) AS owner_birth_date,
               a.owner_age_at_opening, a.has_card, NULL::TEXT AS card_type, s.segment
        FROM analytics.dim_account a
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        LEFT JOIN ml.account_segments s ON s.account_id = a.account_id
        WHERE a.account_id = :account_id;
    """)
    prof = conn.execute(sql_profile, {"account_id": account_id}).mappings().first()
    if not prof:
        raise NotFoundError(f"No account found with id {account_id}.")

    # 2. Activity summary (deliberately omitting latest balance per Section 5.6 & 18.11)
    sql_activity = text("""
        SELECT COUNT(*) AS transactions,
               COUNT(*) FILTER (WHERE NOT c.is_bank_generated) AS customer_transactions,
               CAST(MIN(d.full_date) AS TEXT) AS first_date,
               CAST(MAX(d.full_date) AS TEXT) AS last_date,
               COUNT(DISTINCT d.full_date) FILTER (WHERE f.balance_after < 0) AS negative_balance_days
        FROM analytics.fact_transactions f
        JOIN analytics.dim_date d ON d.date_key = f.date_key
        JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
        WHERE f.account_id = :account_id;
    """)
    act = conn.execute(sql_activity, {"account_id": account_id}).mappings().first()

    # 3. Loan context if any
    sql_loan = text("""
        SELECT l.loan_id, CAST(d.full_date AS TEXT) AS loan_date, l.loan_amount,
               l.duration_months, l.monthly_payment, l.status_code, l.status_desc,
               (l.status_code IN ('B', 'D')) AS is_trouble, NOT l.is_finished AS is_running,
               s.risk_score, s.risk_rank, s.risk_band
        FROM analytics.fact_loans l
        JOIN analytics.dim_date d ON d.date_key = l.date_key
        LEFT JOIN ml.loan_risk_scores s ON s.loan_id = l.loan_id
        WHERE l.account_id = :account_id;
    """)
    loan_row = conn.execute(sql_loan, {"account_id": account_id}).mappings().first()
    loan_info = None
    if loan_row:
        loan_info = {
            "loan_id": int(loan_row["loan_id"]),
            "loan_date": str(loan_row["loan_date"]),
            "loan_amount": round(float(loan_row["loan_amount"]), 2),
            "duration_months": int(loan_row["duration_months"]),
            "monthly_payment": round(float(loan_row["monthly_payment"]), 2),
            "status_code": str(loan_row["status_code"]),
            "status_desc": str(loan_row["status_desc"]),
            "is_trouble": bool(loan_row["is_trouble"]),
            "is_running": bool(loan_row["is_running"]),
            "risk_score": float(loan_row["risk_score"]) if loan_row["risk_score"] is not None else None,
            "risk_rank": int(loan_row["risk_rank"]) if loan_row["risk_rank"] is not None else None,
            "risk_band": str(loan_row["risk_band"]) if loan_row["risk_band"] else None,
        }

    return {
        "kind": "fact",
        "account_id": int(prof["account_id"]),
        "district_id": int(prof["district_id"]),
        "district_name": str(prof["district_name"]),
        "region_name": str(prof["region_name"]),
        "opened_date": str(prof["opened_date"]),
        "frequency": str(prof["frequency"]),
        "owner_client_id": int(prof["owner_client_id"]),
        "owner_gender": str(prof["owner_gender"]),
        "owner_birth_date": str(prof["owner_birth_date"]),
        "owner_age_at_opening": int(prof["owner_age_at_opening"]),
        "total_transactions": int(act["transactions"]) if act else 0,
        "customer_transactions": int(act["customer_transactions"]) if act else 0,
        "first_activity_date": str(act["first_date"]) if act and act["first_date"] else None,
        "last_activity_date": str(act["last_date"]) if act and act["last_date"] else None,
        "negative_balance_days": int(act["negative_balance_days"]) if act else 0,
        "has_card": bool(prof["has_card"]),
        "card_type": str(prof["card_type"]) if prof["card_type"] else None,
        "segment": str(prof["segment"]) if prof["segment"] else None,
        "loan": loan_info,
        "note": "Order of transactions within a single day is unrecorded; latest balance is omitted."
    }


def get_account_transactions(
    conn: Connection,
    account_id: int,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    category: Optional[str] = None,
    direction: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
) -> Dict[str, Any]:
    """Serves GET /accounts/{account_id}/transactions (D2)."""
    # Fetch limit + 1 to compute has_more without an expensive COUNT(*) over millions of rows
    sql = text("""
        SELECT f.trans_id, f.account_id, CAST(d.full_date AS TEXT) AS trans_date,
               f.amount, f.balance_after, f.direction, f.txn_category,
               c.is_bank_generated
        FROM analytics.fact_transactions f
        JOIN analytics.dim_date d ON d.date_key = f.date_key
        JOIN analytics.dim_txn_category c ON c.txn_category = f.txn_category
        WHERE f.account_id = :account_id
          AND (CAST(:from_date AS DATE) IS NULL OR d.full_date >= CAST(:from_date AS DATE))
          AND (CAST(:to_date   AS DATE) IS NULL OR d.full_date <= CAST(:to_date   AS DATE))
          AND (CAST(:category  AS TEXT) IS NULL OR f.txn_category = CAST(:category AS TEXT))
          AND (CAST(:direction AS TEXT) IS NULL OR f.direction = CAST(:direction AS TEXT))
        ORDER BY d.full_date, f.trans_id
        LIMIT :limit_plus_one OFFSET :offset;
    """)

    params = {
        "account_id": account_id,
        "from_date": from_date,
        "to_date": to_date,
        "category": category,
        "direction": direction,
        "limit_plus_one": limit + 1,
        "offset": offset
    }

    rows = conn.execute(sql, params).mappings().all()
    has_more = len(rows) > limit
    returned_rows = rows[:limit]

    items = []
    for r in returned_rows:
        items.append({
            "trans_id": int(r["trans_id"]),
            "account_id": int(r["account_id"]),
            "date": str(r["trans_date"]),
            "amount": round(float(r["amount"]), 2),
            "balance_after": round(float(r["balance_after"]), 2),
            "direction": str(r["direction"]),
            "category_code": str(r["txn_category"]),
            "category_name": str(r["txn_category"]).replace("_", " ").title(),
            "is_bank_generated": bool(r["is_bank_generated"])
        })

    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "has_more": has_more
    }
