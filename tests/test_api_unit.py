"""
test_api_unit.py - Unit tests for FastAPI backend without requiring a live database (T3.2 - T3.5).
Tests error envelopes, request-id propagation, parameter validation, and endpoint schemas.
"""

from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.db import get_db

app = create_app()


@pytest.fixture
def mock_db():
    """Mock database connection returning canned responses."""
    mock_conn = MagicMock()
    return mock_conn


@pytest.fixture
def client(mock_db):
    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------------
# 1. Health Endpoints & Operational Checks
# --------------------------------------------------------------------------

def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "time" in data


def test_request_id_header_in_response(client):
    res = client.get("/health")
    assert "X-Request-ID" in res.headers
    assert len(res.headers["X-Request-ID"]) > 0


def test_custom_request_id_preserved(client):
    custom_id = "test-custom-uuid-12345"
    res = client.get("/health", headers={"X-Request-ID": custom_id})
    assert res.headers.get("X-Request-ID") == custom_id


# --------------------------------------------------------------------------
# 2. Uniform Error Shape & Parameter Validation
# --------------------------------------------------------------------------

def test_validation_error_shape_on_invalid_year(client):
    res = client.get("/analytics/summary?year=1980")  # Valid range is 1993 to 1998
    assert res.status_code == 422
    data = res.json()
    assert "error" in data
    err = data["error"]
    assert err["code"] == "validation_error"
    assert "request_id" in err
    assert len(err["details"]) > 0
    assert any("year" in d["field"] for d in err["details"])


def test_validation_error_shape_on_excessive_limit(client):
    res = client.get("/accounts?limit=9999")  # Max is 500
    assert res.status_code == 422
    data = res.json()
    assert data["error"]["code"] == "validation_error"
    assert any("limit" in d["field"] for d in data["error"]["details"])


def test_validation_error_shape_on_invalid_gender(client):
    res = client.get("/accounts?owner_gender=X")  # Must be M or F
    assert res.status_code == 422
    data = res.json()
    assert data["error"]["code"] == "validation_error"


def test_validation_error_shape_on_invalid_loan_status(client):
    res = client.get("/loans?status=Z")  # Must be A, B, C, or D
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"


# --------------------------------------------------------------------------
# 3. Model Metrics & Predictions Endpoint
# --------------------------------------------------------------------------

def test_predictions_model_endpoint(client):
    res = client.get("/predictions/model")
    assert res.status_code == 200
    data = res.json()
    assert data["kind"] == "fact"
    assert "model_name" in data
    assert "metrics" in data
    assert "limitations" in data
    assert len(data["limitations"]) > 0


# --------------------------------------------------------------------------
# 4. Copilot Endpoints
# --------------------------------------------------------------------------

def test_copilot_status_endpoint(client):
    res = client.get("/copilot/status")
    assert res.status_code == 200
    data = res.json()
    assert "reachable" in data
    assert "model_name" in data
    assert "active_mode" in data


def test_copilot_query_endpoint(client):
    payload = {"question": "What was the total fee income in 1998?"}
    res = client.post("/copilot/query", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["question"] == payload["question"]
    assert "intent" in data
    assert "mode" in data
    assert "answer" in data


def test_settings_allowed_origins_comma_separated_env(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("ALLOWED_ORIGINS", "http://127.0.0.1:8501,http://localhost:8501")
    cfg = Settings(_env_file=None)
    assert cfg.allowed_origins == ["http://127.0.0.1:8501", "http://localhost:8501"]

    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    cfg_star = Settings(_env_file=None)
    assert cfg_star.allowed_origins == ["*"]
