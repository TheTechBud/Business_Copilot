# Business Intelligence Copilot

[![CI Pipeline](https://github.com/TheTechBud/Business_Copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/TheTechBud/Business_Copilot/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-336791.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-Production%20Ready-009688.svg)
![Streamlit](https://img.shields.io/badge/Streamlit-1.67-FF4B4B.svg)
![Tests](https://img.shields.io/badge/Tests-241%20Collected-brightgreen.svg)
![Copilot Eval](https://img.shields.io/badge/Copilot%20Eval-44%2F44%20(Scored%2C%20Offline%20Cache)-brightgreen.svg)

An enterprise-grade, end-to-end banking analytics platform, machine learning credit risk engine, and guarded natural-language GenAI Copilot built on a verified Czech retail banking warehouse (1993–1998, 1.05M transactions).

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph Data_Layer ["1. Data Platform Layer (PostgreSQL 16)"]
        Raw["raw schema\n(8 tables, COPY loaded)"] --> Staging["staging schema\n(Cleaned, typed, decoded)"]
        Staging --> Star["analytics schema\n(Star Schema: 2 Facts, 4 Dims)"]
        Staging --> ML_Schema["ml schema\n(Risk Deciles, RFM Segments)"]
    end

    subgraph Service_Layer ["2. Application & Guardrail Layer"]
        Star & ML_Schema -->|Read-Only Connection Pool| API["FastAPI REST Backend\n(Uniform envelopes, X-Request-ID)"]
        API --> Engine["Copilot Engine\n(Intent Router & Canonical SQL)"]
        Engine --> Validator["SQL Validator\n(validate_sql allow-list)"]
        Engine --> Grounding["Numerical Grounding\n(Extracts & validates evidence)"]
        Ollama["Local LLM (Ollama)\n(Optional Mistral/Qwen enrichment)"] -.-> Engine
    end

    subgraph Presentation_Layer ["3. Presentation & BI"]
        API --> Streamlit["Streamlit Interactive UI\n(Dashboard, Accounts, Loans, Copilot)"]
        Star & ML_Schema -->|bi_reader| PowerBI["Power BI Dashboard\n(22 Verified DAX Measures)"]
    end
```

---

## Key Measured Results

All metrics are deterministically verified by 69 warehouse quality checks, out-of-time model testing, and 241 collected pytest tests (`229` in `tests/` + `12` in `frontend/tests/`).

| Metric / Check | Value | Verification Source |
|---|---:|---|
| **Raw & Warehouse Transactions** | 1,056,320 rows | `sql/02_verify_raw_load.sql` |
| **All-Time Active Accounts** | 4,500 accounts | `analytics.dim_account` |
| **Total Loan Volume Issued** | 103,261,740.00 CZK | `analytics.fact_loans` |
| **Trouble Loan Rate (Delinquent/Default)** | 11.1% (76 / 682 loans) | Wilson 95% CI: [9.0%, 13.7%] |
| **Loan Trouble Predictor (Random Forest)** | **AUROC 0.887 ± 0.048** | 5-fold CV (5 repeats), 22 leakage-safe features |
| **Out-of-Time Generalisation** | **AUROC 0.907** | Pre-1997 Train $\to$ 1997–1998 Test |
| **Top Quintile Risk Review Rule** | **3.63× Lift** | Flagging top 20% identifies 72.4% of trouble loans |
| **RFM Customer Segmentation Parity** | **100.0% Match** | 0 mismatches across 4,500 accounts between SQL & Pandas |
| **GenAI Copilot Evaluation Suite** | **44 / 44 (100.0%) Passing** | 44 scored questions (52 in the bank; 8 open-data questions require an LLM; offline cache) |
| **Warehouse Footprint (`analytics` + `ml`)** | **149.90 MB (0.1464 GB)** | Measured via PostgreSQL `pg_total_relation_size` |

---

## Core Capabilities

### 1. Data Warehouse & Dimensional Modeling
- **Layered Architecture:** Strict data flow from `raw` $\to$ `staging` $\to$ `analytics` (dimensional star schema) $\to$ `ml`.
- **Czech Banking Quirks Handled:** Decodes Czech birth numbers (month $>50$ indicates female clients), splits timestamp card issuance strings, normalizes awkward cash withdrawals (`VYBER`), and maps `?` placeholders to SQL `NULL`.
- **Least-Privilege Security:** Role-based access control with restricted reader roles (`api_reader`, `copilot_reader`, `bi_reader`) locked to `SELECT` on `analytics` and `ml` with strict statement timeouts (5s–10s) and zero access to `raw` or `staging`.

### 2. Statistical Rigor & Leakage-Free ML
- **Hypothesis Testing:** Non-parametric tests (Mann-Whitney U, Cliff's delta, permutation Chi-Square, Benjamini-Hochberg FDR) proving pre-loan liquidity is the primary separator of credit distress ($p = 1.45 \times 10^{-18}$, Cliff's $\delta = -0.63$), while duration and region are statistically independent.
- **Strict Leakage Prevention:** Feature pipeline looks strictly before `loan_date`. Pytest tests deliberately inject future transactions to verify features remain identical.
- **RFM Customer Segmentation:** Continuous percentile cut points classifying all 4,500 accounts into `champions` (23.0%), `loyal` (21.5%), `potential` (29.6%), `low_engagement` (25.4%), and `dormant` (0.5%), verified with 100% SQL-Pandas parity.

### 3. Production FastAPI REST Backend
- **Enterprise Standards:** Uniform response envelopes (`data`, `error`, `pagination`), global request correlation (`X-Request-ID` via `contextvars`), and bounded SQLAlchemy connection pooling.
- **Fully Documented:** OpenAPI 3.0 schema with interactive Swagger (`/docs`) and ReDoc (`/redoc`) documentation.

### 4. Guarded GenAI Copilot
- **Zero Hallucination Architecture:** The language model never supplies numbers. Figures are extracted exclusively from deterministic canonical SQL queries.
- **SQL Allow-List Validator (`copilot/validator.py`):** Regex-based runtime validator called by `copilot/engine.py` before executing every canonical query, enforcing a single `SELECT`, allowed tables/functions, and `LIMIT` bounds.
- **Explicit Evidence Source (`data_source`):** Responses declare `"live"`, `"offline_cache"`, `"error"`, or `None` so database outages never masquerade as live answers; legitimate zero-row results are never replaced with cached figures.
- **Numerical Grounding Check (`copilot/grounding.py`):** Automated response scanner verifying that every number (including `Decimal` values from PostgreSQL) matches evidence before transmission.
- **Causal Language Filter:** Rejects unsubstantiated causal claims ("because", "caused by") in descriptive historical data.

### 5. Streamlit Analytics Frontend
- **Multi-Page Web Dashboard:** Interactive KPIs, time-series trends, client segment explorer, loan risk scoring matrix, and AI Copilot interface.
- **Cognitive Badges:** Visual tagging of figures as **Fact** (deterministic accounting), **Model Score** (relative vulnerability rank), or **Recommendation** to comply with regulatory standards (e.g. SR 11-7).

---

## Quickstart

### Prerequisites
- Python 3.12+
- PostgreSQL 16+ (or Docker Engine / Docker Desktop)

### Option A: Local Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/TheTechBud/Business_Copilot.git
   cd Business_Copilot
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```bash
   python -m pip install -r requirements.lock.txt   # pinned versions (matches CI)
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Set PGPASSWORD, API_DB_PASSWORD, and COPILOT_DB_PASSWORD in .env
   ```

5. **Initialize Database & Seed Data:**
   ```powershell
   # If you have local Berka raw files:
   python src/load_raw_data.py
   python src/build_warehouse.py --rebuild --yes
   python src/create_db_roles.py
   python src/train_loan_risk.py --write-db
   python src/build_segments.py --write-db
   ```

6. **Run the Backend API:**
   ```powershell
   python -m uvicorn app.main:app --app-dir backend --reload --port 8000
   ```
   Open [http://localhost:8000/docs](http://localhost:8000/docs) to explore endpoints.

7. **Run the Streamlit Dashboard (in a second terminal):**
   ```powershell
   python -m streamlit run frontend/app.py
   ```
   Open [http://localhost:8501](http://localhost:8501).

---

### Option B: Docker Compose (Fresh-Clone Demo)

From a fresh clone (no real Berka files required), Docker automatically falls back to the tiny committed **synthetic** seed dump (`docker/db/seed/demo_seed.sql`, 170 KB — 20 accounts, 6 loans, 340 transactions) and shows a clear **DEMO DATA (synthetic)** banner when `DEMO_DATA=1`:

```bash
cp .env.example .env
# Set PGPASSWORD, API_DB_PASSWORD, COPILOT_DB_PASSWORD, BI_DB_PASSWORD in .env
DEMO_DATA=1 docker compose up --build
```
*(Or regenerate the synthetic seed and launch with `make demo`.)*

If you have the full local Berka warehouse, export the real seed dump instead (git-ignored; automatically takes precedence over `demo_seed.sql`):
```powershell
python docker/export_seed.py   # generates docker/db/seed/analytics_ml_seed.sql
docker compose up --build
```

3. **Access Services:**
   * **Streamlit Dashboard:** [http://localhost:8501](http://localhost:8501)
   * **FastAPI Backend & Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
   * **API Health Check:** [http://localhost:8000/health](http://localhost:8000/health)

4. **Tear down cleanly:**
   ```bash
   docker compose down -v
   ```

---

## Repository Structure

```text
Business_Copilot/
├── backend/app/                 # Production FastAPI REST Backend
│   ├── main.py                  # App factory, middleware, router mounts
│   ├── config.py                # Pydantic Settings with hidden secret repr
│   ├── db.py                    # Bounded SQLAlchemy connection pool (read-only)
│   ├── routers/                 # health, analytics, accounts, loans, copilot
│   ├── schemas/                 # Pydantic request/response models
│   └── services/                # Business logic & query orchestration
├── copilot/                     # Guarded Natural-Language Query Engine
│   ├── engine.py                # Pipeline: Pre-check -> Route -> SQL/RAG -> Ground
│   ├── router.py                # Rule-based intent router (15 core intents)
│   ├── validator.py             # AST-based SQL query allowlist validator
│   ├── grounding.py             # Numerical evidence verification & causal blocker
│   ├── retrieval.py             # TF-IDF semantic RAG over documentation
│   ├── composer.py              # Canonical deterministic answer templates
│   ├── llm.py                   # Local Ollama client with graceful degradation
│   ├── semantic_layer.md        # Metric definitions, schema catalog, negative knowledge
│   └── eval/                    # 52-question evaluation harness & runner
├── frontend/                    # Streamlit Multi-Page Web Client
│   ├── app.py                   # Home page & backend health monitors
│   ├── pages/                   # 1_Dashboard, 2_Customers, 3_Loan_Risk, 4_Copilot
│   └── lib/                     # api_client.py, labels.py, charts.py (Plotly)
├── dashboard/                   # Power BI Artifacts
│   ├── measures.dax             # 22 verified DAX measures
│   └── powerbi_spec.md          # Visual canvas specifications & star schema map
├── docker/                      # Multi-Stage Docker & Seed Config
│   ├── backend.Dockerfile       # Multi-stage Python 3.12-slim (non-root appuser)
│   ├── frontend.Dockerfile      # Streamlit container (non-root appuser)
│   ├── export_seed.py           # Automated schema seed dumper
│   └── db/init/                 # PostgreSQL auto-init & role creation scripts
├── databricks/                  # PySpark Medallion parity pipeline
├── docs/                        # Architecture, Terraform, K8s, runbook & evidence docs
├── infra/                       # Terraform IaC modules & least-privilege IAM policies
├── k8s/                         # Kustomize Kubernetes manifests
├── reports/                     # Generated eval, ML, and statistical reports
├── sql/                         # Database Schema Migrations & KPIs
│   ├── 00_create_etl_audit.sql ... 10_create_account_segments.sql
├── src/                         # Pipeline & Machine Learning Source
│   ├── load_raw_data.py         # Streaming COPY loader + audited incremental upsert
│   ├── build_warehouse.py       # Warehouse orchestrator with automatic rollback
│   ├── warehouse_checks.py      # 69 regression & golden-value checks
│   ├── run_statistics.py        # Non-parametric hypothesis testing suite
│   ├── train_loan_risk.py       # Leakage-safe Random Forest risk classifier
│   ├── build_segments.py        # RFM customer segmentation pipeline
│   └── create_db_roles.py       # Least-privilege role provisioning
├── tests/                       # Automated Test Suite (229 tests; + 12 frontend = 241)
│   ├── fixtures/                # Synthetic mini-Berka generator (make_mini_berka.py)
│   ├── test_pipeline_mechanics.py   # Structural pipeline tests for CI without raw data
│   ├── test_pipeline_invariants.py  # Dataset-independent warehouse invariants
│   ├── test_incremental_behaviour.py # Live DB audit, lookback, CDC & dim_date tests
│   ├── test_api_*.py            # Unit, security, contract, and live integration tests
│   ├── test_copilot.py          # Intent routing, grounding, and fallback honesty tests
│   └── test_warehouse.py        # Automated warehouse golden check tests
├── .github/                     # Continuous Integration & Automation
│   ├── workflows/ci.yml         # 7-job (Stages 1–8) GitHub Actions CI workflow
│   ├── workflows/deploy.yml     # OIDC ECR/SSM deployment workflow
│   └── dependabot.yml           # Automated dependency updates
├── docker-compose.yml           # Multi-service stack definition
├── requirements.txt             # Unpinned top-level dev dependencies
├── requirements.lock.txt        # Pinned lockfile used by CI & reproducible installs
└── README.md
```

---

## Testing & Quality Assurance

The test suite covers unit tests, security injection tests, pipeline mechanics, and live database regressions:

```bash
# Run all offline unit & contract tests (no live DB required):
pytest -v --ignore=tests/test_api_live_integration.py --ignore=tests/test_warehouse.py

# Run complete test suite against local database:
$env:PGPASSWORD = "<your-password>"
pytest -v

# Run Copilot evaluation benchmark (44 scored questions; 52 in bank):
python -m copilot.eval
```

**Test Collection:**
- **`tests/`:** `229` collected (unit, security, contract, mechanics, invariants, incremental, warehouse golden, live API, E2E)
- **`frontend/tests/`:** `12` collected
- **Copilot Evaluation Harness:** `44 / 44 scored passed (100.0%, offline reference cache; 8 open_data questions require an LLM)`

---

## Limitations & Honest Scope

1. **Observational & Historical Scope:** The dataset represents a single Czech retail bank between 1993 and 1998 (~4,500 accounts, 682 loans). Findings reflect that historical and geographic environment and cannot be generalized to modern financial systems.
2. **No Intraday Timestamps:** Transactions on the same calendar day lack time-of-day timestamps. The intra-day sequence cannot be reconstructed with certainty; therefore, the API does not claim to report a definitive "closing balance" after specific mid-day events.
3. **Fee Income Proxy:** Because core banking tables do not include a unified P&L revenue column, bank earnings are modeled through a fee income proxy (statement maintenance fees plus penalty interest).
4. **Delinquency Risk, Not Probability:** Loan risk scores are relative vulnerability rankings, not calibrated default probabilities or guarantees of credit default.
5. **Incremental Loader Scope:** `python src/load_raw_data.py --incremental` inserts new rows and applies updates (`ON CONFLICT DO UPDATE ... IS DISTINCT FROM`), but **does not detect deletes** in source files; run `--reload` to reconcile deletions.
6. **Lookback Window for Late Arrivals:** `--incremental` re-reads a configurable window before the watermark (`--lookback-days`, default `7`). Transactions arriving later than that window require `--reload` (or a larger `--lookback-days`).
7. **`YYMMDD` / 1900s Century Assumption:** Raw integer dates and `staging.yymmdd_to_date` assume century `1900` (`930101` → `1993-01-01`). Years ≥ 2000 would compare as smaller than 1999 in the integer watermark and decode into the 1900s without changing the raw date format.

---

## License & Acknowledgements

- **Dataset:** Czech Banking Dataset (PKDD'99 Discovery Challenge), courtesy of Petr Berka and Eva Stankova.
- **Code License:** MIT License. Commercial and educational use permitted.
