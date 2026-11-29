"""
predictions.py - Pydantic models for ML Predictions and Risk Bands (T3.4).
"""

from typing import Any, Dict, List, Literal
from pydantic import BaseModel


class PredictionBandItem(BaseModel):
    band: str
    loans: int
    trouble_loans: int
    trouble_rate_pct: float
    total_loan_amount: float


class PredictionBandsResponse(BaseModel):
    kind: Literal["fact"] = "fact"
    bands: List[PredictionBandItem]
    note: str = "Observed historical trouble rates per risk band."


class ModelMetricsResponse(BaseModel):
    kind: Literal["fact"] = "fact"
    model_name: str
    metrics: Dict[str, Any]
    limitations: List[str]
    features_count: int
    note: str = "Model card loaded from reports/ml/metrics.json."
