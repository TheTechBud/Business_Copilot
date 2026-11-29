"""
test_api_contract.py - OpenAPI Specification & API Contract Test (T3.2 - T3.5).
Verifies that all 15 planned endpoints exist in OpenAPI and adhere to contract specifications.
"""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

EXPECTED_PATHS = [
    "/health",
    "/health/ready",
    "/analytics/summary",
    "/analytics/timeseries",
    "/analytics/categories",
    "/analytics/regions",
    "/accounts",
    "/accounts/{account_id}",
    "/accounts/{account_id}/transactions",
    "/loans",
    "/loans/{loan_id}",
    "/predictions/bands",
    "/predictions/model",
    "/copilot/query",
    "/copilot/status"
]


def test_openapi_schema_contains_all_endpoints():
    res = client.get("/openapi.json")
    assert res.status_code == 200
    schema = res.json()
    paths = schema.get("paths", {})

    for expected in EXPECTED_PATHS:
        assert expected in paths, f"Path '{expected}' missing from OpenAPI specification."


def test_swagger_and_redoc_ui_accessible():
    res_docs = client.get("/docs")
    assert res_docs.status_code == 200
    assert "swagger" in res_docs.text.lower()

    res_redoc = client.get("/redoc")
    assert res_redoc.status_code == 200
    assert "redoc" in res_redoc.text.lower()
