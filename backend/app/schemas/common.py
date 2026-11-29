"""
common.py - Common Pydantic models, generic Page envelope, and error formats (T3.2).
"""

from typing import Generic, List, Literal, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")

KindType = Literal["fact", "model_score", "recommendation"]


class Page(BaseModel, Generic[T]):
    """Standard pagination envelope (Master Plan §18.12)."""
    items: List[T]
    limit: int
    offset: int
    total: Optional[int] = None
    has_more: Optional[bool] = None


class Period(BaseModel):
    year: Optional[int] = None
    region: Optional[str] = None


class ErrorDetail(BaseModel):
    field: Optional[str] = None
    issue: str
    type: Optional[str] = None


class ErrorEnvelope(BaseModel):
    code: str
    message: str
    request_id: str
    details: List[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorEnvelope
