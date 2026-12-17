# Phase 0: Baseline Repository & Platform Audit

**Audit Date:** 2026-12-17  
**Repository:** `github.com/TheTechBud/Business_Copilot`  
**Branch / Base Commit Checked:** `main` (`10e0d3e` prior to spec/audit commits)

---

## 1. Services, Entry Points & Ports

| Component | Entry Point | Start Command | Port | Purpose |
|---|---|---|---|---|
| **FastAPI Backend + Copilot** | `backend/app/main.py` | `python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000` | `8000` | Read-only analytics REST API, loan risk scoring, guarded Copilot, `/health` & `/health/ready` |
| **Streamlit Dashboard** | `frontend/app.py` (pages in `frontend/pages/`) | `python -m streamlit run frontend/app.py --server.port=8501` | `8501` | Multi-page BI UI (`1_Dashboard.py`, `2_Customers.py`, `3_Loan_Risk.py`, `4_Copilot.py`) |
| **PostgreSQL 16 (Docker)** | `docker-compose.yml` (`db` service) | `docker compose up -d db` | `5432` | Warehouse (`raw`, `staging`, `analytics`, `ml`) |
| **ETL: Raw Loader** | `src/load_raw_data.py` | `python src/load_raw_data.py [--reload]` | — | Streams 8 `.asc` files from `Data/raw/` into `raw.*` via single-transaction `psycopg` `COPY` |
| **ETL: Warehouse Builder** | `src/build_warehouse.py` | `python src/build_warehouse.py [--rebuild --yes]` | — | Runs `sql/04_create_staging.sql` + `sql/06_create_analytics.sql` + `55` checks in `src/warehouse_checks.py` |
| **RBAC Role Setup** | `src/create_db_roles.py` | `python src/create_db_roles.py` | — | Creates `bi_reader` (10s timeout), `api_reader` (10s), `copilot_reader` (5s) on `analytics` & `ml` |
| **ML & Segmentation** | `src/train_loan_risk.py`, `src/build_segments.py` | `python src/train_loan_risk.py` / `python src/build_segments.py --write-db` | — | Leakage-free loan trouble model & RFM segmentation (`ml` schema) |

---

## 2. Dockerfiles & Compose Provisioning

- **`docker/backend.Dockerfile`:** Multi-stage `python:3.12-slim` (`builder` installs `gcc`/`libpq-dev` + `requirements.backend.txt`; `runtime` installs `libpq5`, copies `backend/app`, `copilot`, and `reports/ml/metrics.json`). Runs as non-root `appuser` (`uid=1000`), exposes `8000`, defines `HEALTHCHECK` against `http://localhost:8000/health`.
- **`docker/frontend.Dockerfile`:** Single-stage `python:3.12-slim`, installs `requirements.frontend.txt`, copies `frontend/`, runs as non-root `appuser` (`uid=1000`), exposes `8501`, defines `HEALTHCHECK` against `http://localhost:8501/healthz`.
- **`docker-compose.yml`:**
  - `db` (`postgres:16-alpine`): named volume `postgres_data` (`bic_postgres_data`), mounts `./docker/db/init` and `./docker/db/seed` (`analytics_ml_seed.sql` present locally at 80,193,559 bytes), `pg_isready` healthcheck.
  - `api`: depends on `db` (`condition: service_healthy`), `restart: unless-stopped`, binds `127.0.0.1:8000:8000`, `HEALTHCHECK` on `/health`.
  - `frontend`: depends on `api` (`condition: service_healthy`), `restart: unless-stopped`, binds `127.0.0.1:8501:8501`, `HEALTHCHECK` on `/healthz`.

---

## 3. Existing GitHub Actions CI Workflow (`.github/workflows/ci.yml`)

Runs on `push` and `pull_request` to `main` / `master`:
1. **`unit-tests`:** `ubuntu-latest`, Python 3.12 (pip cache), installs `ruff`, `pytest`, `requirements.txt`; runs `ruff check . --ignore E501,E402,F401,F841 || true` (non-blocking); runs `pytest` ignoring `tests/test_api_live_integration.py` and `tests/test_warehouse.py`.
2. **`mechanics`:** Starts `postgres:16-alpine` service container, generates synthetic mini-Berka data (`tests/fixtures/make_mini_berka.py`), executes `01_create_raw_schema.sql` → `src/load_raw_data.py` → `04_create_staging.sql` → `06_create_analytics.sql` → `09_create_ml_schema.sql`, then runs `tests/test_pipeline_mechanics.py` (`RUN_MECHANICS_DB_TESTS=1`).
3. **`security`:** Runs `pip-audit -r requirements.txt || true` (non-blocking) and checks `git ls-files` for tracked `.env` / `.pem` / `credentials.json`.
4. **`docker-smoke`:** Builds `bic-backend:ci` and `bic-frontend:ci`, starts `bic-backend:ci` with dummy DB env vars, and verifies `http://localhost:8000/health` returns HTTP `200`.

---

## 4. Test Inventory & Measured Offline Run

- **Total `pytest` cases collected in `tests/` (`pytest --collect-only -q`):** **198 tests**
  - Offline CI collection (`--ignore=tests/test_api_live_integration.py --ignore=tests/test_warehouse.py`): **117 tests**
  - `tests/test_pipeline_mechanics.py`: **9 tests** (8 offline + 1 live-DB gated by `RUN_MECHANICS_DB_TESTS=1`)
  - Live DB / integration tests excluded from offline run: `tests/test_api_live_integration.py` (8 tests) + `tests/test_warehouse.py` (73 parametrized checks)
- **Measured Local Offline Run (2026-12-17, `.venv` Python 3.12.2):**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest --ignore=tests/test_api_live_integration.py --ignore=tests/test_warehouse.py -rs -q
  ```
  - **Result:** `116 passed, 1 skipped, 6 warnings in 8.90s` (`tests/test_pipeline_mechanics.py:210` skipped because `RUN_MECHANICS_DB_TESTS=1` requires a live PostgreSQL instance).

---

## 5. Database Schema & Dataset Footprint Audit

### Schema Layout (Verified from `sql/*.sql`)
- **`raw` (`sql/01_create_raw_schema.sql`):** 8 normalized source tables with FKs (`district`, `account`, `client`, `disp`, `card`, `loan`, `"order"`, `trans`).
- **`staging` (`sql/04_create_staging.sql`):** 8 cleaned/decoded tables (`district`, `account`, `client`, `disp`, `card`, `loan`, `standing_order`, `trans`) + `staging.yymmdd_to_date(INTEGER)`.
- **`analytics` (`sql/06_create_analytics.sql`):** Star schema with 4 dimensions (`dim_date`, `dim_district`, `dim_account`, `dim_txn_category`) and 2 fact tables (`fact_transactions`, `fact_loans`).
- **`ml` (`sql/09_create_ml_schema.sql`, `sql/10_create_account_segments.sql`):** `ml.loan_risk_scores` and `ml.account_segments` (survive `staging`/`analytics` `--rebuild`).

### Local Raw Data Files (`Data/raw/`)
All 8 `.asc` source files are present locally:
- `trans.asc` (69,406,578 bytes), `order.asc` (273,800), `account.asc` (155,356), `disp.asc` (129,716), `client.asc` (94,820), `card.asc` (31,588), `loan.asc` (27,037), `district.asc` (6,574).

### Live PostgreSQL Runtime & Row Counts
- **Status:** `PENDING LIVE DB RUN` — Port `5432` was unreachable (`False`) and `docker` / `wsl` are not installed on the current Windows host during this audit session.
- **Note:** Prior measured values recorded in `README.md` (1,056,320 `trans` rows, 4,500 `dim_account`, 682 `fact_loans`, 149.90 MB `analytics`+`ml` footprint) have **not** been re-timed in this session and remain flagged for live measurement once PostgreSQL/Docker is started.

---

## 6. Configuration, Secrets & Dependency Pinning Audit

- **Secrets & Env Vars:**
  - `.env` is git-ignored; `.env.example` documents `PG*`, `API_DB_*`, `COPILOT_DB_*`, `BI_DB_*`, `APP_ENV`, `LOG_LEVEL`, `ALLOWED_ORIGINS`, `API_BASE_URL`, `OLLAMA_URL`, `OLLAMA_MODEL`.
  - `backend/app/config.py` uses `pydantic_settings.BaseSettings` with `SecretStr` for `api_db_password`.
  - Observation: local `.env` currently uses `DB_HOST`/`DB_PORT`/`DB_NAME` alongside `API_DB_*` and `COPILOT_DB_*`, whereas `src/db_config.py` expects `PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER`/`PGPASSWORD` (defaults to `localhost:5432/business_analytics_copilot/postgres`).
- **Dependency Pinning Drift:**
  - `requirements.txt` (22 lines), `requirements.backend.txt` (14 lines), and `requirements.frontend.txt` (5 lines) contain **unpinned** package names.
  - `requirements.lock.txt` contains 29 pinned packages from an earlier ML phase and is **missing** FastAPI/Uvicorn/Streamlit/Plotly/Httpx/Pydantic-Settings. Pinning these cleanly is tracked in Phase 1.
