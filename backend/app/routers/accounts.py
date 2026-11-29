"""
accounts.py - Accounts and Transactions endpoints (T3.5).
Serves questions D2, D3, G3, R1.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Path
from sqlalchemy.engine import Connection

from app.db import get_db
from app.schemas.common import Page
from app.schemas.accounts import (
    AccountListItem,
    AccountDetail,
    TransactionItem
)
from app.services import accounts_service

router = APIRouter(prefix="/accounts", tags=["Accounts & Customers"])


@router.get(
    "",
    response_model=Page[AccountListItem],
    summary="Paginated customer accounts list (D3)"
)
def list_accounts(
    region: Optional[str] = Query(None, description="Filter region name"),
    owner_gender: Optional[str] = Query(None, pattern="^(M|F)$", description="Filter gender: M or F"),
    has_loan: Optional[bool] = Query(None, description="Filter whether account holds an issued loan"),
    sort: str = Query("account_id", description="Sort order: account_id, opened_date, opened_date_desc"),
    limit: int = Query(50, ge=1, le=500, description="Page size (1-500)"),
    offset: int = Query(0, ge=0, description="Offset (>=0)"),
    conn: Connection = Depends(get_db)
):
    """Answers Question D3. Golden check: total 4,500 accounts; gender F gives 2,208 accounts."""
    return accounts_service.list_accounts(
        conn=conn,
        region=region,
        owner_gender=owner_gender,
        has_loan=has_loan,
        sort=sort,
        limit=limit,
        offset=offset
    )


@router.get(
    "/{account_id}",
    response_model=AccountDetail,
    summary="Comprehensive customer profile & activity summary (G3, R1)"
)
def get_account_detail(
    account_id: int = Path(..., ge=1, description="Account ID"),
    conn: Connection = Depends(get_db)
):
    """Answers Questions G3, R1. Note: Latest balance is intentionally omitted due to intra-day transaction ordering ambiguity."""
    return accounts_service.get_account(conn=conn, account_id=account_id)


@router.get(
    "/{account_id}/transactions",
    response_model=Page[TransactionItem],
    summary="Chronological transaction ledger with has_more pagination (D2)"
)
def get_account_transactions(
    account_id: int = Path(..., ge=1, description="Account ID"),
    from_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Earliest date YYYY-MM-DD"),
    to_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Latest date YYYY-MM-DD"),
    category: Optional[str] = Query(None, description="Transaction category filter"),
    direction: Optional[str] = Query(None, pattern="^(credit|debit)$", description="credit or debit"),
    limit: int = Query(50, ge=1, le=500, description="Page size (1-500)"),
    offset: int = Query(0, ge=0, description="Offset (>=0)"),
    conn: Connection = Depends(get_db)
):
    """Answers Question D2. Returns paginated transaction records with has_more flag."""
    return accounts_service.get_account_transactions(
        conn=conn,
        account_id=account_id,
        from_date=from_date,
        to_date=to_date,
        category=category,
        direction=direction,
        limit=limit,
        offset=offset
    )
