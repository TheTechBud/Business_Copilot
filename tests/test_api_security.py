"""
test_api_security.py - Security tests for API input validation and info-leak prevention (T3.6).
Proves that SQL injection fragments and large payloads fail safely without leaking SQL or filepaths.
"""

from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.db import get_db
from app.config import Settings

app = create_app()


@pytest.fixture
def mock_db():
    mock_conn = MagicMock()
    # Return empty query results for parameter queries that reach the db safely
    mock_cursor = MagicMock()
    mock_cursor.mappings.return_value.all.return_value = []
    mock_cursor.scalar.return_value = 0
    mock_conn.execute.return_value = mock_cursor
    return mock_conn


@pytest.fixture
def client(mock_db):
    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_password_never_leaks_in_settings_repr():
    """Proves SecretStr prevents password leakage in string/repr representations."""
    test_settings = Settings(
        API_DB_PASSWORD="super_secret_production_password_xyz"
    )
    repr_str = repr(test_settings)
    str_val = str(test_settings)

    assert "super_secret_production_password_xyz" not in repr_str
    assert "super_secret_production_password_xyz" not in str_val
    assert "**********" in repr_str


def test_request_payload_too_large(client):
    """Proves 16 KB payload limit middleware returns 413."""
    oversized_data = "A" * (20 * 1024)  # 20 KB
    res = client.post(
        "/copilot/query",
        content=oversized_data,
        headers={"content-type": "application/json", "content-length": str(len(oversized_data))}
    )
    assert res.status_code == 413
    data = res.json()
    assert data["error"]["code"] == "payload_too_large"


@pytest.mark.parametrize("malicious_param", [
    "' OR '1'='1",
    "1; DROP TABLE analytics.fact_loans;",
    "'; EXEC xp_cmdshell('dir');--",
    "UNION SELECT null, null, null--",
    "<script>alert('xss')</script>"
])
def test_sql_injection_parameters_safe(client, malicious_param):
    """
    Proves SQL injection fragments in query parameters are either rejected by
    Pydantic validation (422) or bound safely without error leakage.
    """
    # 1. Test in region parameter
    res = client.get(f"/analytics/summary?region={malicious_param}")
    # Must not return 500 internal server error or leak raw SQL
    assert res.status_code in [200, 400, 422]
    content_text = res.text
    assert "DROP TABLE" not in content_text
    assert "syntax error" not in content_text
    assert "pg_catalog" not in content_text

    # 2. Test in sort parameter
    res_sort = client.get(f"/accounts?sort={malicious_param}")
    assert res_sort.status_code in [400, 422]
    assert "error" in res_sort.json()


def test_error_bodies_do_not_contain_paths_or_stack_traces(client):
    """Proves error bodies do not expose system filepaths."""
    res = client.get("/accounts/non_numeric_id")
    assert res.status_code == 422
    err_body = res.text
    assert "D:\\" not in err_body
    assert "/home/" not in err_body
    assert "Traceback" not in err_body
