"""
grounding.py - Numerical Grounding and Causal Language Guardrail (T3.9 & §21.2).

Follows Master Plan Section 21.2:
  1. Numbers: Extract every number from candidate text. Verify each number
     appears in the evidence rows (or is a derivable ratio/percentage/quotient).
  2. Causal wording: Disallow phrases like "because", "caused by", "due to",
     "proves", "will default", "probability of default", "always", "never".
  3. Automatic Fallback: If verification fails, caller must discard candidate
     text and fall back to the deterministic template answer.
"""

from __future__ import annotations

from decimal import Decimal
import re
from typing import Any, Dict, List, Optional, Set, Tuple


FORBIDDEN_CAUSAL_PHRASES = [
    r"\bbecause\b",
    r"\bcaused\s+by\b",
    r"\bdue\s+to\b",
    r"\bproves\b",
    r"\bwill\s+default\b",
    r"\bprobability\s+of\s+default\b",
    r"\balways\b",
    r"\bnever\b",
]

# Standard years and harmless integers permitted in prose
ALLOWED_LITERAL_NUMBERS = {
    1993, 1994, 1995, 1996, 1997, 1998,
    1, 2, 3, 4, 5, 10, 12, 20, 24, 30, 36, 48, 50, 60, 100
}


def extract_numbers_from_text(text: str) -> List[float]:
    """
    Extracts all numerical values (integers, floats, percentages, comma-separated)
    from a string of text.
    """
    cleaned = text.replace("CZK", " ").replace("czk", " ").replace("%", " ")

    pattern = r"(?<!\w)([-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)(?!\w)"
    matches = re.findall(pattern, cleaned)

    numbers = []
    for m in matches:
        m_str = m.replace(",", "")
        try:
            val = float(m_str)
            numbers.append(val)
        except ValueError:
            pass

    return numbers


def collect_evidence_numbers(rows: List[Dict[str, Any]]) -> Set[float]:
    """Recursively collects numerical values and derived percentages from SQL evidence rows."""
    raw_nums: List[float] = []

    for r in rows:
        if isinstance(r, dict):
            for v in r.values():
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float, Decimal)):
                    raw_nums.append(float(v))
                elif isinstance(v, str):
                    for num in extract_numbers_from_text(v):
                        raw_nums.append(num)
        elif isinstance(r, (list, tuple)):
            for v in r:
                if isinstance(v, bool):
                    continue
                if isinstance(v, (int, float, Decimal)):
                    raw_nums.append(float(v))

    evidence_nums: Set[float] = set()
    for n in raw_nums:
        evidence_nums.add(round(n, 2))
        evidence_nums.add(round(n, 4))
        evidence_nums.add(round(n, 1))

    # Add pairwise quotients (percentages) for derived ratios (e.g. 76 / 682 -> 11.1%)
    for i, a in enumerate(raw_nums):
        for j, b in enumerate(raw_nums):
            if i != j and b != 0 and 0 < abs(a / b) < 1.0:
                pct = (a / b) * 100.0
                evidence_nums.add(round(pct, 1))
                evidence_nums.add(round(pct, 2))
                evidence_nums.add(round(a / b, 4))

    return evidence_nums


def check_causal_language(text: str) -> Tuple[bool, Optional[str]]:
    """Checks for forbidden causal claims or certainty statements."""
    for phrase in FORBIDDEN_CAUSAL_PHRASES:
        if re.search(phrase, text, re.IGNORECASE):
            return False, f"Forbidden causal or certainty phrase found: '{phrase.replace(r'\b', '').strip()}'"
    return True, None


def verify_grounding(
    candidate_text: str,
    evidence_rows: List[Dict[str, Any]],
    tolerance: float = 0.05
) -> Tuple[bool, Optional[str]]:
    """
    Verifies that all numbers in candidate_text exist in evidence_rows (or allowed sets)
    and that no forbidden causal statements appear.
    """
    causal_ok, causal_err = check_causal_language(candidate_text)
    if not causal_ok:
        return False, causal_err

    text_numbers = extract_numbers_from_text(candidate_text)
    evidence_numbers = collect_evidence_numbers(evidence_rows)

    for num in text_numbers:
        if int(num) in ALLOWED_LITERAL_NUMBERS or num in ALLOWED_LITERAL_NUMBERS:
            continue

        matched = False
        for ev in evidence_numbers:
            if abs(num - ev) <= tolerance:
                matched = True
                break
            if abs(num - (ev * 100.0)) <= 0.2:
                matched = True
                break
            if abs((num * 100.0) - ev) <= 0.2:
                matched = True
                break

        if not matched:
            return False, f"Ungrounded number detected: {num} does not exist in query evidence."

    return True, None
