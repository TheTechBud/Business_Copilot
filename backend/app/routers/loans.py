"""
loans.py - Loans and Risk Scoring endpoints (T3.4).
Serves questions D4, P1, R1.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Path
from sqlalchemy.engine import Connection

from app.db import get_db
from app.schemas.common import Page
from app.schemas.loans import (
    LoanListItem,
    LoanDetail
)
from app.services import loans_service

router = APIRouter(prefix="/loans", tags=["Loans & Risk"])


@router.get(
    "",
    response_model=Page[LoanListItem],
    summary="Paginated loans list with risk rank and status filter (D4, P1, R1)"
)
def list_loans(
    status: Optional[str] = Query(None, pattern="^(A|B|C|D)$", description="Loan status: A, B, C, or D"),
    band: Optional[str] = Query(None, pattern="^(high|medium|low)$", description="Risk band: high, medium, low"),
    region: Optional[str] = Query(None, description="Region name"),
    running_only: Optional[bool] = Query(None, description="Filter running loans only (status C and D)"),
    is_trouble: Optional[bool] = Query(None, description="Filter trouble loans (status B or D)"),
    sort: str = Query("risk_rank", description="Sort order: risk_rank, loan_amount, loan_date, loan_id"),
    limit: int = Query(50, ge=1, le=500, description="Page size (1-500)"),
    offset: int = Query(0, ge=0, description="Offset (>=0)"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions D4, P1, R1. Golden checks: total 682 loans, status D gives 45, status B gives 31."""
    return loans_service.list_loans(
        conn=conn,
        status=status,
        band=band,
        region=region,
        running_only=running_only,
        is_trouble=is_trouble,
        sort=sort,
        limit=limit,
        offset=offset
    )


@router.get(
    "/{loan_id}",
    response_model=LoanDetail,
    summary="Loan detail, ML risk score, rank, and top contributing risk factors (G3, P1)"
)
def get_loan_detail(
    loan_id: int = Path(..., ge=1, description="Loan ID"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions G3, P1. Provides historical loan outcome and pre-loan leakage-free risk explanation."""
    return loans_service.get_loan(conn=conn, loan_id=loan_id)
