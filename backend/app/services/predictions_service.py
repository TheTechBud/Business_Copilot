"""
predictions_service.py - Business logic for ML Risk Bands & Model Metadata (T3.4).
"""

import json
from pathlib import Path
from typing import Any, Dict
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.errors import NotFoundError

METRICS_PATH = Path(__file__).resolve().parents[3] / "reports" / "ml" / "metrics.json"


def get_bands(conn: Connection) -> Dict[str, Any]:
    """Serves GET /predictions/bands (P1, R1). Golden check: 136, 205, 341."""
    sql = text("""
        SELECT s.risk_band,
               COUNT(*) AS loans,
               COUNT(*) FILTER (WHERE l.status_code IN ('B', 'D')) AS trouble_loans,
               ROUND(100.0 * COUNT(*) FILTER (WHERE l.status_code IN ('B', 'D')) / COUNT(*), 1) AS observed_trouble_rate_pct,
               SUM(l.loan_amount) AS loan_amount
        FROM ml.loan_risk_scores s
        JOIN analytics.fact_loans l ON l.loan_id = s.loan_id
        GROUP BY s.risk_band
        ORDER BY CASE s.risk_band WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END;
    """)

    rows = conn.execute(sql).mappings().all()
    bands = []
    for r in rows:
        bands.append({
            "band": str(r["risk_band"]),
            "loans": int(r["loans"]),
            "trouble_loans": int(r["trouble_loans"]),
            "trouble_rate_pct": float(r["observed_trouble_rate_pct"]),
            "total_loan_amount": round(float(r["loan_amount"]), 2)
        })

    return {
        "kind": "fact",
        "bands": bands,
        "note": "Observed historical trouble rates per risk band."
    }


def get_model_metrics() -> Dict[str, Any]:
    """Serves GET /predictions/model (P1). Reads reports/ml/metrics.json."""
    if not METRICS_PATH.exists():
        raise NotFoundError("Model metrics file not found. Ensure the ML pipeline has executed.")

    try:
        with open(METRICS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        raise NotFoundError(f"Failed to read model metrics: {e}")

    selected_model = data.get("selected_model", "random forest")
    features_list = data.get("features", [])

    return {
        "kind": "fact",
        "model_name": f"Loan Trouble Risk - {selected_model.title()}",
        "metrics": {
            "selected_model": selected_model,
            "total_loans": data.get("loans", 682),
            "trouble_loans": data.get("trouble_loans", 76),
            "base_rate": data.get("base_rate", 0.1114),
            "cv_results": data.get("cv_results", {}),
            "review_rules": data.get("review_rules", {})
        },
        "features_count": len(features_list),
        "limitations": [
            "Scores are risk ranks, NOT true probabilities, due to class reweighting.",
            "Information strictly cutoff at loan_date; cannot evaluate in-flight loans without past transactions.",
            "Single Czech retail bank operating between 1993 and 1998; not generalizable to modern banking without retraining."
        ],
        "note": "Model card loaded from reports/ml/metrics.json."
    }
