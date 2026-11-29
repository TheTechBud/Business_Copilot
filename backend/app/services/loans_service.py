"""
loans_service.py - Business logic & parameterised SQL for loans & risk scoring (T3.4).
Returns plain Python dictionaries without importing FastAPI.
"""

import json
from typing import Any, Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.errors import NotFoundError, BadRequestError

LOAN_SORT_ALLOWLIST = {
    "risk_rank": "s.risk_rank ASC NULLS LAST, l.loan_id ASC",
    "loan_amount": "l.loan_amount DESC, l.loan_id ASC",
    "loan_date": "d.full_date DESC, l.loan_id ASC",
    "loan_id": "l.loan_id ASC"
}


VALID_REGIONS = {
    "Prague", "central Bohemia", "south Bohemia", "west Bohemia",
    "north Bohemia", "east Bohemia", "south Moravia", "north Moravia"
}


def list_loans(
    conn: Connection,
    status: Optional[str] = None,
    band: Optional[str] = None,
    region: Optional[str] = None,
    running_only: Optional[bool] = None,
    is_trouble: Optional[bool] = None,
    sort: str = "risk_rank",
    limit: int = 50,
    offset: int = 0
) -> Dict[str, Any]:
    """Serves GET /loans (D4, P1, R1)."""
    if sort not in LOAN_SORT_ALLOWLIST:
        raise BadRequestError(f"Unsupported sort '{sort}'. Allowed: {list(LOAN_SORT_ALLOWLIST.keys())}")
    if region is not None and region not in VALID_REGIONS:
        raise BadRequestError(f"Invalid region specified. Allowed regions: {sorted(list(VALID_REGIONS))}")

    order_by_clause = LOAN_SORT_ALLOWLIST[sort]

    sql_count = text("""
        SELECT COUNT(*) AS total
        FROM analytics.fact_loans l
        JOIN analytics.dim_account a ON a.account_id = l.account_id
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        LEFT JOIN ml.loan_risk_scores s ON s.loan_id = l.loan_id
        WHERE (CAST(:status AS TEXT) IS NULL OR l.status_code = CAST(:status AS TEXT))
          AND (CAST(:band   AS TEXT) IS NULL OR s.risk_band = CAST(:band AS TEXT))
          AND (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT))
          AND (CAST(:running_only AS BOOLEAN) IS NOT TRUE OR NOT l.is_finished)
          AND (CAST(:is_trouble AS BOOLEAN) IS NULL OR (l.status_code IN ('B', 'D')) = CAST(:is_trouble AS BOOLEAN));
    """)

    sql_data = text(f"""
        SELECT l.loan_id, l.account_id, dd.district_name, dd.region AS region_name,
               CAST(d.full_date AS TEXT) AS loan_date, l.loan_amount, l.duration_months,
               l.monthly_payment, l.status_code, l.status_desc,
               (l.status_code IN ('B', 'D')) AS is_trouble,
               NOT l.is_finished AS is_running,
               s.risk_score, s.risk_rank, s.risk_band
        FROM analytics.fact_loans l
        JOIN analytics.dim_date d ON d.date_key = l.date_key
        JOIN analytics.dim_account a ON a.account_id = l.account_id
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        LEFT JOIN ml.loan_risk_scores s ON s.loan_id = l.loan_id
        WHERE (CAST(:status AS TEXT) IS NULL OR l.status_code = CAST(:status AS TEXT))
          AND (CAST(:band   AS TEXT) IS NULL OR s.risk_band = CAST(:band AS TEXT))
          AND (CAST(:region AS TEXT) IS NULL OR dd.region = CAST(:region AS TEXT))
          AND (CAST(:running_only AS BOOLEAN) IS NOT TRUE OR NOT l.is_finished)
          AND (CAST(:is_trouble AS BOOLEAN) IS NULL OR (l.status_code IN ('B', 'D')) = CAST(:is_trouble AS BOOLEAN))
        ORDER BY {order_by_clause}
        LIMIT :limit OFFSET :offset;
    """)

    params = {
        "status": status,
        "band": band,
        "region": region,
        "running_only": running_only,
        "is_trouble": is_trouble,
        "limit": limit,
        "offset": offset
    }

    total = int(conn.execute(sql_count, params).scalar() or 0)
    rows = conn.execute(sql_data, params).mappings().all()

    items = []
    for r in rows:
        items.append({
            "loan_id": int(r["loan_id"]),
            "account_id": int(r["account_id"]),
            "district_name": str(r["district_name"]),
            "region_name": str(r["region_name"]),
            "loan_date": str(r["loan_date"]),
            "loan_amount": round(float(r["loan_amount"]), 2),
            "duration_months": int(r["duration_months"]),
            "monthly_payment": round(float(r["monthly_payment"]), 2),
            "status_code": str(r["status_code"]),
            "status_desc": str(r["status_desc"]),
            "is_trouble": bool(r["is_trouble"]),
            "is_running": bool(r["is_running"]),
            "risk_score": float(r["risk_score"]) if r["risk_score"] is not None else None,
            "risk_rank": int(r["risk_rank"]) if r["risk_rank"] is not None else None,
            "risk_band": str(r["risk_band"]) if r["risk_band"] else None
        })

    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "total": total,
        "has_more": (offset + len(items)) < total
    }


def get_loan(conn: Connection, loan_id: int) -> Dict[str, Any]:
    """Serves GET /loans/{loan_id} (G3, P1)."""
    sql = text("""
        SELECT l.loan_id, l.account_id, a.district_id, dd.district_name, dd.region AS region_name,
               CAST(d.full_date AS TEXT) AS loan_date, l.loan_amount, l.duration_months,
               l.monthly_payment, l.status_code, l.status_desc,
               (l.status_code IN ('B', 'D')) AS is_trouble,
               NOT l.is_finished AS is_running,
               s.risk_score, s.risk_rank, s.risk_band, s.top_factors,
               (SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE l2.status_code IN ('B', 'D')) / COUNT(*), 1)
                FROM ml.loan_risk_scores s2 JOIN analytics.fact_loans l2 ON l2.loan_id = s2.loan_id
                WHERE s2.risk_band = s.risk_band) AS band_observed_trouble_rate_pct
        FROM analytics.fact_loans l
        JOIN analytics.dim_date d ON d.date_key = l.date_key
        JOIN analytics.dim_account a ON a.account_id = l.account_id
        JOIN analytics.dim_district dd ON dd.district_id = a.district_id
        LEFT JOIN ml.loan_risk_scores s ON s.loan_id = l.loan_id
        WHERE l.loan_id = :loan_id;
    """)

    row = conn.execute(sql, {"loan_id": loan_id}).mappings().first()
    if not row:
        raise NotFoundError(f"No loan found with id {loan_id}.")

    # Parse top_factors JSON if stored as string or list
    raw_factors = row["top_factors"]
    parsed_factors = []
    if isinstance(raw_factors, str):
        try:
            parsed_factors = json.loads(raw_factors)
        except Exception:
            parsed_factors = []
    elif isinstance(raw_factors, list):
        parsed_factors = raw_factors

    return {
        "loan_id": int(row["loan_id"]),
        "account_id": int(row["account_id"]),
        "district_id": int(row["district_id"]),
        "district_name": str(row["district_name"]),
        "region_name": str(row["region_name"]),
        "loan_date": str(row["loan_date"]),
        "loan_amount": round(float(row["loan_amount"]), 2),
        "duration_months": int(row["duration_months"]),
        "monthly_payment": round(float(row["monthly_payment"]), 2),
        "status_code": str(row["status_code"]),
        "status_desc": str(row["status_desc"]),
        "is_trouble": bool(row["is_trouble"]),
        "is_running": bool(row["is_running"]),
        "risk_score": float(row["risk_score"]) if row["risk_score"] is not None else None,
        "risk_rank": int(row["risk_rank"]) if row["risk_rank"] is not None else None,
        "risk_band": str(row["risk_band"]) if row["risk_band"] else None,
        "observed_band_trouble_rate": float(row["band_observed_trouble_rate_pct"]) if row["band_observed_trouble_rate_pct"] is not None else None,
        "top_factors": parsed_factors,
        "kind": "fact_and_score",
        "note": "Risk score is a rank-based measure, not a probability. Association, not cause."
    }


def get_highest_risk_running_loans(conn: Connection, n: int = 10) -> List[Dict[str, Any]]:
    """Serves Copilot intent I9 & recommendation rule a."""
    sql = text("""
        SELECT s.risk_rank, s.loan_id, s.risk_score, s.risk_band,
               l.loan_amount, l.status_code, s.top_factors
        FROM ml.loan_risk_scores s
        JOIN analytics.fact_loans l ON l.loan_id = s.loan_id
        WHERE NOT l.is_finished AND s.risk_band = 'high'
        ORDER BY s.risk_rank
        LIMIT :n;
    """)
    rows = conn.execute(sql, {"n": n}).mappings().all()
    results = []
    for r in rows:
        results.append(dict(r))
    return results
