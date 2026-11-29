"""
copilot.py - GenAI Copilot query and status endpoints (T3.8).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.config import settings
from app.db import get_db
from app.schemas.copilot import (
    CopilotQueryRequest,
    CopilotQueryResponse,
    CopilotStatusResponse
)
from copilot.engine import execute_copilot_query
from copilot.llm import check_ollama_status

router = APIRouter(prefix="/copilot", tags=["GenAI Copilot"])


@router.get("/status", response_model=CopilotStatusResponse, summary="Copilot service and LLM connectivity status")
def get_copilot_status():
    """Checks whether Ollama local LLM is reachable and returns the active execution mode."""
    status = check_ollama_status()
    reachable = status.get("reachable", False)
    has_model = status.get("model_available", False)

    return {
        "reachable": reachable,
        "model_name": status.get("model_name", settings.ollama_model),
        "active_mode": "llm" if (reachable and has_model) else "templates",
        "ollama_url": status.get("url", settings.ollama_url)
    }


@router.post("/query", response_model=CopilotQueryResponse, summary="Natural language business intelligence query")
def query_copilot(req: CopilotQueryRequest, conn: Connection = Depends(get_db)):
    """Processes natural language questions, executing verified SQL queries or answering definitions."""
    result = execute_copilot_query(req.question, db=conn)
    return result
