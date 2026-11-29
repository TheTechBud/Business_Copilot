"""
loans.py - Pydantic models for Loans and Risk explanations (T3.4).
"""

from typing import List, Literal, Optional
from pydantic import BaseModel


class Factor(BaseModel):
    feature: str
    label: str
    value: Optional[float] = None
    typical: float
    effect: float


class LoanRisk(BaseModel):
    risk_score: float
    risk_rank: int
    risk_band: Literal["high", "medium", "low"]
    top_factors: List[Factor]
    kind: Literal["model_score"] = "model_score"
    note: str = "A rank-based score, not a probability. Association, not cause."


class LoanListItem(BaseModel):
    loan_id: int
    account_id: int
    district_name: str
    region_name: str
    loan_date: str
    loan_amount: float
    duration_months: int
    monthly_payment: float
    status_code: str
    status_desc: str
    is_trouble: bool
    is_running: bool
    risk_score: Optional[float] = None
    risk_rank: Optional[int] = None
    risk_band: Optional[str] = None


class LoanDetail(BaseModel):
    loan_id: int
    account_id: int
    district_id: int
    district_name: str
    region_name: str
    loan_date: str
    loan_amount: float
    duration_months: int
    monthly_payment: float
    status_code: str
    status_desc: str
    is_trouble: bool
    is_running: bool
    risk_score: Optional[float] = None
    risk_rank: Optional[int] = None
    risk_band: Optional[str] = None
    observed_band_trouble_rate: Optional[float] = None
    top_factors: List[Factor] = []
    kind: Literal["fact_and_score"] = "fact_and_score"
    note: str = "Risk score is a rank-based measure, not a probability. Association, not cause."
