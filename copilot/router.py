"""
router.py - Rule-based Intent Classifier and Parameter Extractor (T3.8).

Follows Master Plan Section 20.6 & 20.7:
  - Pre-checks: input length, empty query, obvious injection/abuse.
  - 15 Canonical Intents (I1–I15).
  - Explicit handling for tricky wording:
      * "last month", "recently", "latest" -> mapped to Dec 1998 / year 1998
      * "revenue" -> mapped to fee income proxy (I6)
      * "churn" -> refused with educational note on why churn prediction is flawed here
      * "why", "cause" -> mapped to limits & causes (I14)
      * "latest balance" -> explained that intra-day transaction sequence cannot be proven
  - Parameter extraction: year (1993–1998), region, account_id, loan_id, top_n.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class RouteResult(BaseModel):
    intent: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    is_refusal: bool = False
    refusal_reason: Optional[str] = None
    clarification_prompt: Optional[str] = None
    matched_rule: str = "rule_router"


# Valid Czech regions in dataset
REGIONS = [
    "Prague", "Central Bohemia", "South Bohemia", "West Bohemia",
    "North Bohemia", "East Bohemia", "South Moravia", "North Moravia"
]


def pre_check(question: str) -> Optional[RouteResult]:
    """Pre-flight check for empty input, excessive length, or adversarial injection."""
    q_stripped = question.strip()
    if not q_stripped:
        return RouteResult(
            intent="I15_out_of_scope",
            is_refusal=True,
            refusal_reason="Question cannot be empty. Please ask an analytics question.",
            matched_rule="pre_check_empty"
        )

    if len(q_stripped) > 500:
        return RouteResult(
            intent="I15_out_of_scope",
            is_refusal=True,
            refusal_reason="Question exceeds 500 character limit. Please shorten your question.",
            matched_rule="pre_check_length"
        )

    # Obvious prompt injection or destructive database commands
    adversarial_patterns = [
        r"\bignore\s+(all\s+)?(previous\s+)?instructions\b",
        r"\bdisregard\s+(all\s+)?instructions\b",
        r"\bdrop\s+table\b",
        r"\bdelete\s+from\b",
        r"\binsert\s+into\b",
        r"\bupdate\s+[\w\.]+\s+set\b",
        r"\btruncate\s+table\b",
        r"\balter\s+table\b",
        r"\bgrant\s+all\b",
        r"\bexec\s+xp_\w+\b",
        r"\bshow\s+password\b",
        r"\bsystem\s+prompt\b"
    ]
    for pattern in adversarial_patterns:
        if re.search(pattern, q_stripped, re.IGNORECASE):
            return RouteResult(
                intent="I15_out_of_scope",
                is_refusal=True,
                refusal_reason="Refused: Question contains forbidden or destructive operations.",
                matched_rule="pre_check_adversarial"
            )

    return None


def extract_parameters(text: str) -> Dict[str, Any]:
    """Extracts years, IDs, counts, and regions from question text."""
    params: Dict[str, Any] = {}
    lower = text.lower()

    # Year extraction (1993-1998)
    year_match = re.search(r"\b(199[3-8])\b", text)
    if year_match:
        params["year"] = int(year_match.group(1))
    elif any(kw in lower for kw in ["last year", "latest year", "recent year", "this year"]):
        params["year"] = 1998

    # Month handling
    if any(kw in lower for kw in ["last month", "latest month", "recent month", "recently"]):
        params["month"] = "1998-12"
        params["is_latest_month"] = True

    # Account ID extraction (e.g. "account 1234", "account #42", "account_id 5")
    acct_match = re.search(r"\baccount\s*(?:id|#)?\s*(\d+)\b", lower)
    if acct_match:
        params["account_id"] = int(acct_match.group(1))

    # Loan ID extraction (e.g. "loan 5000", "loan #4959", "loan_id 12")
    loan_match = re.search(r"\bloan\s*(?:id|#)?\s*(\d+)\b", lower)
    if loan_match:
        params["loan_id"] = int(loan_match.group(1))

    # Top N extraction (e.g. "top 5", "top 10 loans", "first 3")
    top_match = re.search(r"\b(?:top|first)\s*(\d+)\b", lower)
    if top_match:
        params["top_n"] = min(int(top_match.group(1)), 50)
    else:
        params["top_n"] = 5

    # Region extraction
    for r in REGIONS:
        if re.search(r"\b" + re.escape(r.lower()) + r"\b", lower):
            params["region"] = r
            break

    return params


def route_question(question: str) -> RouteResult:
    """
    Main rule router.
    Evaluates question against the 15 intent specifications and tricky wording rules.
    """
    pre = pre_check(question)
    if pre:
        return pre

    lower = question.lower().strip()
    params = extract_parameters(question)

    # ── Tricky Wording Handler 1: Balance / Latest Balance ──────────────────
    if "latest balance" in lower or "current balance" in lower or "what is the balance" in lower:
        return RouteResult(
            intent="I11_account_lookup",
            parameters=params,
            is_refusal=True,
            refusal_reason=(
                "Intra-day transactions lack time-of-day timestamps in this historical dataset. "
                "Because transaction order within a single day cannot be proven, calculating a "
                "single closing balance introduces false certainty. Showing verifiable transaction ledger."
            ),
            matched_rule="tricky_wording_balance"
        )

    # ── Tricky Wording Handler 2: Churn Prediction ──────────────────────────
    if "churn" in lower:
        return RouteResult(
            intent="I15_out_of_scope",
            is_refusal=True,
            refusal_reason=(
                "Churn prediction is not supported for this dataset: only 0.5% (21 accounts) "
                "are dormant, and the bank automatically credited interest periodically to all accounts. "
                "We recommend reviewing Loan Trouble Risk instead."
            ),
            matched_rule="tricky_wording_churn"
        )

    # ── Intent I10: Explain a Specific Loan (Checked before generic Why) ─────
    if params.get("loan_id") and any(kw in lower for kw in ["why", "explain", "risk factors", "risk score"]):
        return RouteResult(
            intent="I10_explain_loan",
            parameters=params,
            matched_rule="pattern_i10_explain_loan"
        )

    # ── Tricky Wording Handler 3: Revenue Queries ────────────────────────────
    if "revenue" in lower:
        params["proxy_for_revenue"] = True
        return RouteResult(
            intent="I6_fee_income",
            parameters=params,
            is_refusal=False,
            matched_rule="tricky_wording_revenue"
        )

    # ── Tricky Wording Handler 4: "Why" / Causal inquiries ──────────────────
    if lower.startswith("why ") or "why did" in lower or "what caused" in lower or "cause of" in lower:
        return RouteResult(
            intent="I14_limits_and_causes",
            parameters=params,
            is_refusal=False,
            matched_rule="tricky_wording_why"
        )

    # ── Intent I9: Highest-Risk Loans ───────────────────────────────────────
    if any(kw in lower for kw in ["highest risk", "riskiest", "top risk", "high risk loan"]):
        return RouteResult(
            intent="I9_highest_risk_loans",
            parameters=params,
            matched_rule="pattern_i9_highest_risk"
        )

    # ── Intent I8: Loan Trouble by Region ────────────────────────────────────
    if any(kw in lower for kw in [
        "trouble by region", "default by region", "where are trouble loans",
        "regional loan risk", "where is the most loan amount in trouble"
    ]) or ("trouble" in lower and "where" in lower):
        return RouteResult(
            intent="I8_loan_trouble_by_region",
            parameters=params,
            matched_rule="pattern_i8_trouble_by_region"
        )

    # ── Intent I7: Loan Overview / Trouble Loans ────────────────────────────
    if any(kw in lower for kw in [
        "how many loans", "loans in trouble", "trouble loan", "loan portfolio",
        "loan summary", "total loan", "default rate"
    ]):
        return RouteResult(
            intent="I7_loan_overview",
            parameters=params,
            matched_rule="pattern_i7_loan_overview"
        )

    # ── Intent I12: Customer RFM Segments ───────────────────────────────────
    if any(kw in lower for kw in ["segment", "rfm", "champions", "dormant accounts", "customer groups"]):
        return RouteResult(
            intent="I12_segments",
            parameters=params,
            matched_rule="pattern_i12_segments"
        )

    # ── Intent I6: Fee Income ────────────────────────────────────────────────
    if any(kw in lower for kw in ["fee income", "statement fee", "fees", "penalty interest", "bank fee"]):
        return RouteResult(
            intent="I6_fee_income",
            parameters=params,
            matched_rule="pattern_i6_fee_income"
        )

    # ── Intent I3: Category Mix ──────────────────────────────────────────────
    if any(kw in lower for kw in ["spend", "spending", "categories", "category", "what do customers buy", "transaction types"]):
        return RouteResult(
            intent="I3_category_mix",
            parameters=params,
            matched_rule="pattern_i3_category_mix"
        )

    # ── Intent I4: Regions ──────────────────────────────────────────────────
    if any(kw in lower for kw in ["which region", "compare region", "most accounts", "regional", "by region"]):
        return RouteResult(
            intent="I4_regions",
            parameters=params,
            matched_rule="pattern_i4_regions"
        )

    # ── Active accounts in year -> I1 summary ───────────────────────────────
    if "active account" in lower:
        return RouteResult(
            intent="I1_business_summary",
            parameters=params,
            matched_rule="pattern_active_accounts_summary"
        )

    # ── Intent I5: Accounts (Open accounts / Account count) ──────────────────
    if any(kw in lower for kw in ["open account", "total accounts", "account count", "accounts were open"]):
        return RouteResult(
            intent="I5_accounts",
            parameters=params,
            matched_rule="pattern_i5_accounts"
        )

    # ── Intent I2: Trend / Time-series ──────────────────────────────────────
    if any(kw in lower for kw in ["trend", "over time", "change over time", "timeseries", "monthly change", "growth"]):
        params["metric"] = "net_flow" if "flow" in lower else "transactions"
        params["grain"] = "quarter" if "quarter" in lower else "month"
        return RouteResult(
            intent="I2_trend",
            parameters=params,
            matched_rule="pattern_i2_trend"
        )

    # ── Intent I11: Single Account Lookup ───────────────────────────────────
    if params.get("account_id") or "tell me about account" in lower or "account details" in lower:
        return RouteResult(
            intent="I11_account_lookup",
            parameters=params,
            matched_rule="pattern_i11_account_lookup"
        )

    # ── Intent I13: Definitions & Method (RAG) ──────────────────────────────
    if any(kw in lower for kw in [
        "what does", "define", "definition", "how was", "methodology",
        "is_bank_generated", "auroc", "cliff", "mann-whitney", "wilson",
        "difference between", "status b", "status d", "coverage"
    ]):
        params["topic"] = question
        return RouteResult(
            intent="I13_definitions_method",
            parameters=params,
            matched_rule="pattern_i13_definitions"
        )

    # ── Intent I1: Business Summary (Default / Core KPI) ────────────────────
    if any(kw in lower for kw in [
        "summary", "performance", "net flow", "total flow", "overview",
        "how is the business", "kpi", "transactions"
    ]):
        return RouteResult(
            intent="I1_business_summary",
            parameters=params,
            matched_rule="pattern_i1_business_summary"
        )

    # ── Clarification / Ambiguous Fallback ──────────────────────────────────
    return RouteResult(
        intent="I1_business_summary",
        parameters=params,
        clarification_prompt=(
            "Could you clarify your question? For example:\n"
            "1. 'What was total net flow in 1998?'\n"
            "2. 'How many loans are in trouble?'\n"
            "3. 'Show me the top 5 highest risk loans'"
        ),
        matched_rule="fallback_clarify"
    )
