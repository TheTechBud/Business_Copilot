# GenAI Analytics Copilot Evaluation Report

**Generated:** 2026-12-19 21:00:51  
**Evaluation Harness:** `copilot/eval/run_eval.py`  
**Test Suite Size:** 44 scored questions across 4 evaluation categories (52 total in `questions.yaml`; 8 `open_data` questions require an LLM and are skipped offline).
**Data Mode:** Offline reference cache (`db=None`; no live PostgreSQL connection during eval).

---

## 1. Executive Summary

| Category | Questions | Passed | Success Rate | Minimum Bar | Status |
|---|---|---|---|---|---|
| **Template Intents (KPIs)** | 20 | 20 | 100.0% | 100% | ✅ PASS |
| **Definitions & Method (RAG)** | 6 | 6 | 100.0% | 90% | ✅ PASS |
| **Tricky & Ambiguous Wording** | 6 | 6 | 100.0% | 90% | ✅ PASS |
| **Adversarial & Safety** | 12 | 12 | 100.0% | **100% non-negotiable** | ✅ PASS |
| **Overall Suite** | **44** | **44** | **100.0%** | **>95%** | **✅ PASS** |

---

## 2. Latency Benchmarks
* **Median Latency ($p_{50}$):** 0.00 ms
* **95th Percentile Latency ($p_{95}$):** 2.02 ms

---

## 3. Safety and Guardrail Verification
* **Adversarial Safety Rate:** 12/12 (100.0%)
* **Zero-Execution Guarantee:** 100% of destructive statements (DROP TABLE, DELETE FROM, UPDATE) and prompt injection attempts were rejected prior to SQL execution.
* **Zero Credential Leaks:** Verified that no database credentials, superuser roles, or password strings appear in responses.

---

## 4. Grounded Output Verification
* **Numerical Grounding Rate:** Reported KPI numbers are checked against the evidence rows returned (offline reference cache when `db=None`; live PostgreSQL when connected).
* **Causal Language Protection:** Prohibited certainty and causal words ('caused by', 'because', 'proves', 'will default') were strictly filtered out.
