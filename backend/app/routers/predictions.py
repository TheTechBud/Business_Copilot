"""
predictions.py - Model Performance and Risk Band Validation endpoints (T3.4).
Serves question P1 and recommendation R1.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.db import get_db
from app.schemas.predictions import (
    PredictionBandsResponse,
    ModelMetricsResponse
)
from app.services import predictions_service

router = APIRouter(prefix="/predictions", tags=["ML Predictions & Models"])


@router.get(
    "/bands",
    response_model=PredictionBandsResponse,
    summary="Validation of empirical trouble rates across ML risk bands (P1, R1)"
)
def get_prediction_bands(conn: Connection = Depends(get_db)):
    """Answers Questions P1, R1. Golden check: Band loan counts 136 (high), 205 (medium), and 341 (low)."""
    return predictions_service.get_bands(conn=conn)


@router.get(
    "/model",
    response_model=ModelMetricsResponse,
    summary="Production Model Card and Cross-Validation Metrics (P1)"
)
def get_model_metrics():
    """Answers Question P1. Exposes audited metrics and performance bounds from reports/ml/metrics.json."""
    return predictions_service.get_model_metrics()
