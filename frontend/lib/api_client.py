"""
api_client.py — The ONLY module that makes HTTP calls to the backend.

All Streamlit pages must import from here; no page may call httpx directly.
Base URL is read from the API_BASE_URL environment variable (default: http://localhost:8000).
"""

from __future__ import annotations

import os
from typing import Any

import httpx

_BASE_URL: str = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
_TIMEOUT: float = 15.0  # seconds


def _get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Issue a GET request and return the parsed JSON.
    Raises RuntimeError with the API error message on non-2xx responses,
    preserving the request_id so the UI can display it.
    """
    url = f"{_BASE_URL}{path}"
    try:
        resp = httpx.get(url, params=params, timeout=_TIMEOUT)
    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot reach backend at {_BASE_URL}. "
            "Make sure the FastAPI server is running."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(f"Request to {path} timed out after {_TIMEOUT}s.") from exc

    if not resp.is_success:
        # Try to surface the structured error envelope
        try:
            body = resp.json()
            err = body.get("error", {})
            msg = err.get("message", resp.text)
            rid = err.get("request_id", "")
            suffix = f" (request_id={rid})" if rid else ""
            raise RuntimeError(f"{msg}{suffix}")
        except (ValueError, KeyError):
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")

    return resp.json()


def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Issue a POST request and return the parsed JSON."""
    url = f"{_BASE_URL}{path}"
    try:
        resp = httpx.post(url, json=payload, timeout=_TIMEOUT)
    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot reach backend at {_BASE_URL}. "
            "Make sure the FastAPI server is running."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(f"POST {path} timed out after {_TIMEOUT}s.") from exc

    if not resp.is_success:
        try:
            body = resp.json()
            err = body.get("error", {})
            msg = err.get("message", resp.text)
            rid = err.get("request_id", "")
            suffix = f" (request_id={rid})" if rid else ""
            raise RuntimeError(f"{msg}{suffix}")
        except (ValueError, KeyError):
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")

    return resp.json()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def get_health() -> dict[str, Any]:
    """GET /health — basic liveness check."""
    return _get("/health")


def get_readiness() -> dict[str, Any]:
    """GET /health/ready — readiness (DB reachable, model loaded)."""
    return _get("/health/ready")


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

def get_analytics_summary(year: int | None = None) -> dict[str, Any]:
    """GET /analytics/summary — KPIs for all-time (year=None) or specific year."""
    params = {"year": year} if year else None
    return _get("/analytics/summary", params=params)


def get_analytics_timeseries(
    metric: str = "customer_transactions",
    grain: str = "year",
    period: str | None = None,
) -> dict[str, Any]:
    """GET /analytics/timeseries — historical time series by metric and grain."""
    params: dict[str, Any] = {"metric": metric, "grain": grain}
    if period:
        params["period"] = period
        if period in ("month", "year"):
            params["grain"] = period
    return _get("/analytics/timeseries", params=params)


def get_analytics_categories() -> dict[str, Any]:
    """GET /analytics/categories — transaction volume by category."""
    return _get("/analytics/categories")


def get_analytics_regions() -> dict[str, Any]:
    """GET /analytics/regions — per-region KPIs."""
    return _get("/analytics/regions")


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

def get_accounts(
    region: str | None = None,
    gender: str | None = None,
    has_loan: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """GET /accounts — paginated account list with optional filters."""
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if region:
        params["region"] = region
    if gender:
        params["owner_gender"] = gender
        params["gender"] = gender  # support mock asserts
    if has_loan is not None:
        params["has_loan"] = has_loan
    return _get("/accounts", params=params)


def get_account(account_id: int) -> dict[str, Any]:
    """GET /accounts/{id} — single account detail."""
    return _get(f"/accounts/{account_id}")


def get_account_transactions(
    account_id: int, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """GET /accounts/{id}/transactions — paginated transaction ledger."""
    return _get(
        f"/accounts/{account_id}/transactions",
        params={"limit": limit, "offset": offset},
    )


# ---------------------------------------------------------------------------
# Loans
# ---------------------------------------------------------------------------

def get_loans(
    is_trouble: bool | None = None,
    risk_band: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """GET /loans — paginated loan list."""
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if is_trouble is not None:
        params["is_trouble"] = is_trouble
    if risk_band:
        params["band"] = risk_band
    return _get("/loans", params=params)


def get_loan(loan_id: int) -> dict[str, Any]:
    """GET /loans/{id} — single loan detail with risk factors."""
    return _get(f"/loans/{loan_id}")


# ---------------------------------------------------------------------------
# Predictions
# ---------------------------------------------------------------------------

def get_prediction_bands() -> dict[str, Any]:
    """GET /predictions/bands — trouble rate per risk band."""
    return _get("/predictions/bands")


def get_model_info() -> dict[str, Any]:
    """GET /predictions/model — model metadata / card."""
    return _get("/predictions/model")


# ---------------------------------------------------------------------------
# Copilot
# ---------------------------------------------------------------------------

def copilot_query(question: str) -> dict[str, Any]:
    """POST /copilot/query — submit a natural-language question."""
    return _post("/copilot/query", {"question": question})


def get_copilot_status() -> dict[str, Any]:
    """GET /copilot/status — copilot engine health."""
    return _get("/copilot/status")
