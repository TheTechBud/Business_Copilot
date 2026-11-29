"""
health.py - Health and Readiness endpoints (T3.2).
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Response, status
import httpx

from app.db import ping_db
from app.config import settings

router = APIRouter(tags=["Operations"])


@router.get("/health", summary="Basic liveness check")
def health() -> dict:
    """GET /health: Returns ok status, version and current timestamp without database access."""
    return {
        "status": "ok",
        "version": "1.0.0",
        "time": datetime.now(timezone.utc).isoformat()
    }


@router.get("/health/ready", summary="Readiness check for database and LLM")
def ready(response: Response) -> dict:
    """GET /health/ready: Checks connection pool and LLM availability. Returns 503 if DB is unreachable."""
    db_ok = ping_db()

    # Check Ollama connectivity without blocking long
    llm_reachable = False
    try:
        r = httpx.get(f"{settings.ollama_url}/api/tags", timeout=1.0)
        llm_reachable = (r.status_code == 200)
    except Exception:
        llm_reachable = False

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "error",
            "database": "unavailable",
            "llm_reachable": llm_reachable,
            "time": datetime.now(timezone.utc).isoformat()
        }

    return {
        "status": "ok",
        "database": "ok",
        "llm_reachable": llm_reachable,
        "time": datetime.now(timezone.utc).isoformat()
    }
