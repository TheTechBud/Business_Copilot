"""
analytics.py - Analytics endpoints reproducing golden checks (T3.3).
Serves questions D1, D2, D3, D4, G1, R1.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from app.db import get_db
from app.schemas.analytics import (
    AnalyticsSummary,
    TimeseriesResponse,
    CategoryMixResponse,
    RegionalAnalyticsResponse
)
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/summary",
    response_model=AnalyticsSummary,
    summary="Core banking KPIs for an optional year and region (D1, D2, D4)"
)
def get_analytics_summary(
    year: Optional[int] = Query(None, ge=1993, le=1998, description="Filter year (1993-1998)"),
    region: Optional[str] = Query(None, description="Filter Czech region"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions D1, D2, D4. Reproduces all golden values from Master Plan §8 and §18.11."""
    return analytics_service.get_summary(conn=conn, year=year, region=region)


@router.get(
    "/timeseries",
    response_model=TimeseriesResponse,
    summary="Historical time series by month or year (D1, G1)"
)
def get_analytics_timeseries(
    metric: str = Query(
        "customer_transactions",
        description="Metric name: customer_transactions, active_accounts, net_flow, credits, debits, fee_income"
    ),
    grain: str = Query("year", pattern="^(year|month)$", description="Aggregation grain: year or month"),
    year_from: int = Query(1993, ge=1993, le=1998, description="Start year (>= 1993)"),
    year_to: int = Query(1998, ge=1993, le=1998, description="End year (<= 1998)"),
    region: Optional[str] = Query(None, description="Optional region filter"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions D1, G1. Metric customer_transactions at year grain reproduces [19209, 61794, 90155, 133052, 192063, 219524]."""
    return analytics_service.get_timeseries(
        conn=conn,
        metric=metric,
        grain=grain,
        year_from=year_from,
        year_to=year_to,
        region=region
    )


@router.get(
    "/categories",
    response_model=CategoryMixResponse,
    summary="Transaction category volume and monetary share breakdown (D2)"
)
def get_analytics_categories(
    year: Optional[int] = Query(None, ge=1993, le=1998, description="Optional filter year (1993-1998)"),
    conn: Connection = Depends(get_db)
):
    """Answers Question D2. Returns 12 transaction categories with exact transaction count and monetary percentage shares."""
    return analytics_service.get_categories(conn=conn, year=year)


@router.get(
    "/regions",
    response_model=RegionalAnalyticsResponse,
    summary="Regional customer activity, net flow, and loan exposure (D3, R1)"
)
def get_analytics_regions(
    year: Optional[int] = Query(None, ge=1993, le=1998, description="Optional filter year (1993-1998)"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions D3, R1. Reproduces the 8 Czech regions summary table from Master Plan §8.5."""
    return analytics_service.get_regions(conn=conn, year=year)
