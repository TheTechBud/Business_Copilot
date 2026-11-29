"""
accounts.py - Pydantic models for Accounts & Transactions endpoints (T3.5).
"""

from typing import List, Literal, Optional
from pydantic import BaseModel


class AccountListItem(BaseModel):
    account_id: int
    district_id: int
    district_name: str
    region_name: str
    opened_date: str
    owner_gender: str
    has_loan: bool
    segment: Optional[str] = None


class AccountLoanInfo(BaseModel):
    loan_id: int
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


class AccountDetail(BaseModel):
    kind: Literal["fact"] = "fact"
    account_id: int
    district_id: int
    district_name: str
    region_name: str
    opened_date: str
    frequency: str
    owner_client_id: int
    owner_gender: str
    owner_birth_date: str
    owner_age_at_opening: int
    total_transactions: int
    customer_transactions: int
    first_activity_date: Optional[str] = None
    last_activity_date: Optional[str] = None
    negative_balance_days: int
    has_card: bool
    card_type: Optional[str] = None
    segment: Optional[str] = None
    loan: Optional[AccountLoanInfo] = None
    note: str = "Order of transactions within a single day is unrecorded; latest balance is omitted."


class TransactionItem(BaseModel):
    trans_id: int
    account_id: int
    date: str
    amount: float
    balance_after: float
    direction: str
    category_code: str
    category_name: str
    is_bank_generated: bool
