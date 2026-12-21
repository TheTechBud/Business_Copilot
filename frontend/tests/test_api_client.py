"""
test_api_client.py — Unit tests for frontend/lib/api_client.py

All HTTP calls are mocked with unittest.mock (no live server needed).
Tests verify:
  - Correct URL construction
  - Correct query parameter passing
  - Correct JSON parsing and return value
  - RuntimeError is raised on non-2xx with structured error envelope
  - RuntimeError is raised on connection failure
  - POST payload is forwarded correctly
"""

import sys
import pathlib
from unittest.mock import MagicMock, patch

import pytest

# Make lib importable
_HERE = pathlib.Path(__file__).parent
_FRONTEND = _HERE.parent
if str(_FRONTEND) not in sys.path:
    sys.path.insert(0, str(_FRONTEND))

from lib import api_client


# ── Helpers ───────────────────────────────────────────────────────────────────

def _mock_resp(json_data: dict, status_code: int = 200):
    resp = MagicMock()
    resp.is_success = status_code < 400
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.text = str(json_data)
    return resp


# ── GET helpers ───────────────────────────────────────────────────────────────

@patch("lib.api_client.httpx.get")
def test_get_health_calls_correct_url(mock_get):
    mock_get.return_value = _mock_resp({"status": "ok"})
    result = api_client.get_health()
    mock_get.assert_called_once()
    args, kwargs = mock_get.call_args
    assert args[0].endswith("/health")
    assert result == {"status": "ok"}


@patch("lib.api_client.httpx.get")
def test_get_analytics_summary_returns_data(mock_get):
    payload = {"all_time": {"customer_transactions": 715797}, "year_1998": {}}
    mock_get.return_value = _mock_resp(payload)
    result = api_client.get_analytics_summary()
    assert result["all_time"]["customer_transactions"] == 715797


@patch("lib.api_client.httpx.get")
def test_get_analytics_timeseries_passes_period_param(mock_get):
    mock_get.return_value = _mock_resp({"data": []})
    api_client.get_analytics_timeseries(period="quarter")
    _, kwargs = mock_get.call_args
    assert kwargs.get("params", {}).get("period") == "quarter"


@patch("lib.api_client.httpx.get")
def test_get_accounts_passes_all_filters(mock_get):
    mock_get.return_value = _mock_resp({"data": [], "total": 0, "has_more": False})
    api_client.get_accounts(region="Prague", gender="M", has_loan=True, limit=10, offset=0)
    _, kwargs = mock_get.call_args
    p = kwargs.get("params", {})
    assert p["region"] == "Prague"
    assert p["gender"] == "M"
    assert p["has_loan"] is True
    assert p["limit"] == 10


@patch("lib.api_client.httpx.get")
def test_get_account_uses_correct_path(mock_get):
    mock_get.return_value = _mock_resp({"account_id": 42})
    result = api_client.get_account(42)
    args, _ = mock_get.call_args
    assert args[0].endswith("/accounts/42")
    assert result["account_id"] == 42


@patch("lib.api_client.httpx.get")
def test_get_prediction_bands_returns_data(mock_get):
    payload = {"data": [{"risk_band": "high", "loan_count": 136}]}
    mock_get.return_value = _mock_resp(payload)
    result = api_client.get_prediction_bands()
    assert result["data"][0]["risk_band"] == "high"


# ── Error handling ─────────────────────────────────────────────────────────────

@patch("lib.api_client.httpx.get")
def test_raises_runtime_error_on_404_with_envelope(mock_get):
    err_resp = {"error": {"code": "NOT_FOUND", "message": "Account not found", "request_id": "abc123"}}
    mock_get.return_value = _mock_resp(err_resp, status_code=404)
    with pytest.raises(RuntimeError, match="Account not found"):
        api_client.get_account(99999)


@patch("lib.api_client.httpx.get")
def test_raises_runtime_error_on_500(mock_get):
    mock_get.return_value = _mock_resp({"detail": "Internal Error"}, status_code=500)
    with pytest.raises(RuntimeError):
        api_client.get_health()


@patch("lib.api_client.httpx.get")
def test_raises_runtime_error_on_connect_error(mock_get):
    import httpx
    mock_get.side_effect = httpx.ConnectError("refused")
    with pytest.raises(RuntimeError, match="Cannot reach backend"):
        api_client.get_health()


# ── POST helpers ──────────────────────────────────────────────────────────────

@patch("lib.api_client.httpx.post")
def test_copilot_query_posts_question(mock_post):
    mock_post.return_value = _mock_resp({"intent": "total_net_flow", "answer": "CZK 197M"})
    result = api_client.copilot_query("What is total net flow?")
    _, kwargs = mock_post.call_args
    assert kwargs["json"]["question"] == "What is total net flow?"
    assert result["intent"] == "total_net_flow"


@patch("lib.api_client.httpx.post")
def test_copilot_query_raises_on_error(mock_post):
    mock_post.return_value = _mock_resp(
        {"error": {"message": "Query too long", "request_id": "x1"}},
        status_code=400,
    )
    with pytest.raises(RuntimeError, match="Query too long"):
        api_client.copilot_query("x" * 1000)


def test_demo_data_flag_detection(monkeypatch):
    from lib import labels

    monkeypatch.delenv("DEMO_DATA", raising=False)
    assert labels.is_demo_data() is False

    for truthy in ("1", "true", "TRUE", "yes"):
        monkeypatch.setenv("DEMO_DATA", truthy)
        assert labels.is_demo_data() is True

    monkeypatch.setenv("DEMO_DATA", "0")
    assert labels.is_demo_data() is False
