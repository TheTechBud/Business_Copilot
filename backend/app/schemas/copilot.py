"""
copilot.py - Pydantic models for Copilot Query and Status endpoints (T3.8).
"""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class CopilotQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500, description="Natural language analytics question")


class CopilotQueryResponse(BaseModel):
    question: str
    intent: str
    mode: Literal["templates", "llm", "fallback"]
    data_source: Optional[Literal["live", "offline_cache", "error"]] = None
    sql_query: Optional[str] = None
    answer: str
    kind: Literal["fact", "model_score", "recommendation", "clarification"]
    data: Optional[List[Dict[str, Any]]] = None
    limit_note: Optional[str] = None
    request_id: Optional[str] = None
    latency_ms: Optional[float] = None


class CopilotStatusResponse(BaseModel):
    reachable: bool
    model_name: str
    active_mode: str
    ollama_url: str
