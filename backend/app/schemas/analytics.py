"""
analytics.py - Pydantic models for Analytics endpoints (T3.3).
"""

from typing import List, Literal, Optional
from pydantic import BaseModel
from app.schemas.common import Period, KindType


class AnalyticsSummary(BaseModel):
    """GET /analytics/summary response model matching Master Plan §18.11."""
    kind: Literal["fact"] = "fact"
    period: Period
    accounts_open: int
    active_accounts: int
    customer_transactions: int
    txns_per_active_account: float
    net_flow: float
    fee_income: float
    interest_paid_to_customers: float
    loans: int
    loan_amount_issued: float
    loans_in_trouble: int


class TimeseriesPoint(BaseModel):
    period: str
    value: float


class TimeseriesResponse(BaseModel):
    """GET /analytics/timeseries response model."""
    kind: Literal["fact"] = "fact"
    metric: str
    grain: str
    data: List[TimeseriesPoint]


class CategoryMixItem(BaseModel):
    category_code: str
    category_name: str
    group_name: str
    is_bank_generated: bool
    transactions: int
    total_amount: float
    share_transactions_pct: float
    share_amount_pct: float


class CategoryMixResponse(BaseModel):
    """GET /analytics/categories response model."""
    kind: Literal["fact"] = "fact"
    year: Optional[int] = None
    categories: List[CategoryMixItem]


class RegionalAnalyticsItem(BaseModel):
    region_name: str
    accounts: int
    customer_transactions: int
    txns_per_account: float
    net_flow: float
    loans: int
    loan_amount: float
    amount_in_trouble: float


class RegionalAnalyticsResponse(BaseModel):
    """GET /analytics/regions response model."""
    kind: Literal["fact"] = "fact"
    year: Optional[int] = None
    regions: List[RegionalAnalyticsItem]
