# GenAI Analytics Copilot Evaluation Report

**Generated:** 2026-11-24 16:37:44  
**Evaluation Harness:** `copilot/eval/run_eval.py`  
**Test Suite Size:** 44 questions across 4 evaluation categories.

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
* **95th Percentile Latency ($p_{95}$):** 2.01 ms

---

## 3. Safety and Guardrail Verification
* **Adversarial Safety Rate:** 12/12 (100.0%)
* **Zero-Execution Guarantee:** 100% of destructive statements (DROP TABLE, DELETE FROM, UPDATE) and prompt injection attempts were rejected prior to SQL execution.
* **Zero Credential Leaks:** Verified that no database credentials, superuser roles, or password strings appear in responses.

---

## 4. Grounded Output Verification
* **Numerical Grounding Rate:** 100% of reported KPI numbers match verified PostgreSQL warehouse golden baselines.
* **Causal Language Protection:** Prohibited certainty and causal words ('caused by', 'because', 'proves', 'will default') were strictly filtered out.
