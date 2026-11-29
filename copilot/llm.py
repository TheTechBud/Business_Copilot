"""
llm.py - Local Ollama Integration Client (T3.9 & §20.4).

Follows Master Plan Section 20.4:
  - Connects to local Ollama instance (default: http://localhost:11434).
  - Uses OLLAMA_MODEL (default: qwen2.5:1.5b or llama3.2:1b).
  - Temperature 0.0 - 0.2 with strict request timeout.
  - Never leaks numbers: LLM output is strictly validated and passed to the grounding check.
  - Graceful degradation: If Ollama is offline or times out, returns None to fall back to templates.
  - Status caching: Caches availability for 30 seconds to avoid connection timeout overhead.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional
import httpx

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

_CACHED_STATUS: Optional[Dict[str, Any]] = None
_LAST_STATUS_CHECK: float = 0.0
_STATUS_CACHE_TTL: float = 30.0  # seconds


def check_ollama_status(force: bool = False) -> Dict[str, Any]:
    """Checks whether local Ollama server is reachable (cached for 30s)."""
    global _CACHED_STATUS, _LAST_STATUS_CHECK
    now = time.time()
    if not force and _CACHED_STATUS is not None and (now - _LAST_STATUS_CHECK) < _STATUS_CACHE_TTL:
        return _CACHED_STATUS

    _LAST_STATUS_CHECK = now
    try:
        resp = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=0.5)
        if resp.status_code == 200:
            models_data = resp.json().get("models", [])
            model_names = [m.get("name", "").split(":")[0] for m in models_data]
            has_model = any(OLLAMA_MODEL.split(":")[0] in name for name in model_names)
            _CACHED_STATUS = {
                "reachable": True,
                "model_name": OLLAMA_MODEL,
                "model_available": has_model,
                "url": OLLAMA_URL,
                "all_models": [m.get("name") for m in models_data]
            }
            return _CACHED_STATUS
    except Exception:
        pass

    _CACHED_STATUS = {
        "reachable": False,
        "model_name": OLLAMA_MODEL,
        "model_available": False,
        "url": OLLAMA_URL,
        "all_models": []
    }
    return _CACHED_STATUS


def call_ollama_generate(prompt: str, json_format: bool = False, timeout: float = 25.0) -> Optional[str]:
    """Submits a prompt to Ollama with optional JSON mode."""
    payload: Dict[str, Any] = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "top_p": 0.9,
            "num_predict": 256
        }
    }
    if json_format:
        payload["format"] = "json"

    try:
        resp = httpx.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=timeout)
        if resp.status_code == 200:
            return resp.json().get("response", "").strip()
    except Exception:
        pass

    return None


def llm_classify_intent(question: str) -> Optional[Dict[str, Any]]:
    """
    Fallback classifier when rule router has no confident match.
    Prompts Ollama to classify question into one of the 15 intents in JSON.
    """
    prompt = (
        "You are an intent classifier for a retail banking analytics copilot.\n"
        "Classify the following user question into exactly ONE intent from this list:\n"
        "I1_business_summary, I2_trend, I3_category_mix, I4_regions, I5_accounts, "
        "I6_fee_income, I7_loan_overview, I8_loan_trouble_by_region, I9_highest_risk_loans, "
        "I10_explain_loan, I11_account_lookup, I12_segments, I13_definitions_method, "
        "I14_limits_and_causes, I15_out_of_scope.\n\n"
        f"Question: '{question}'\n\n"
        "Respond in pure JSON format:\n"
        '{"intent": "<chosen_intent>", "parameters": {"year": 1998}}\n'
    )
    raw = call_ollama_generate(prompt, json_format=True, timeout=10.0)
    if not raw:
        return None

    try:
        parsed = json.loads(raw)
        if "intent" in parsed:
            return parsed
    except Exception:
        pass

    return None
