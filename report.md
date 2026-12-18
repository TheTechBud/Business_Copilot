# Business Copilot: Audit & Execution Report

**Living Source of Truth & QA Record**  
**Repository:** `github.com/TheTechBud/Business_Copilot`  
**Spec Reference:** [Business_Copilot_Cloud_DevOps_Build_Spec.md](Business_Copilot_Cloud_DevOps_Build_Spec.md)  
**Study Guide:** [study_notes.md](study_notes.md)  
**Last Updated:** 2026-12-18

---

## 1. Plan Audit Summary

### 1.1 What Was Already Strong in the Original Spec
- **Realism & Cost Discipline:** Enforced AWS Free Tier guardrails (billing alarm first, explicit `terraform destroy` path, avoiding EKS control-plane cost via local `kind`/`minikube`).
- **Learn-Before-Automating Progression:** Required manual AWS console/CLI setup prior to Terraform IaC so every VPC, SG, and IAM link is understood.
- **Security Posture:** Required GitHub Actions **OIDC** (no static AWS keys), `.env` isolation, non-root containers, and private RDS subnets.
- **Zero-Fabrication Rule:** Mandated that all metrics, test counts, and durations come from real runs with saved evidence.

### 1.2 Gaps Identified (From Data Engineer & Cloud Engineer Hiring Perspectives)
1. **Stale Baseline Assumptions:** Inspected repository artifacts show several Phase 1–2 items already exist (`docker/backend.Dockerfile` multi-stage + non-root `appuser`, `docker/frontend.Dockerfile`, `docker-compose.yml`, `/health` and `/health/ready` in `backend/app/routers/health.py`, **198** collected tests in `tests/`, and a 4-job `.github/workflows/ci.yml`), while `docs/`, `infra/`, `k8s/`, and `deploy.yml` do not exist yet.
2. **Non-Blocking CI Quality Gates:** `.github/workflows/ci.yml` currently appends `|| true` to both `ruff check` and `pip-audit`, allowing lint/vulnerability failures to pass silently.
3. **Dependency Lock Drift:** `requirements.txt`, `requirements.backend.txt`, and `requirements.frontend.txt` are unpinned, while `requirements.lock.txt` contains only 29 older Phase 2–3 packages (missing `fastapi`, `uvicorn`, `streamlit`, `plotly`, `httpx`, etc.).
4. **Missing Production Data Engineering Patterns:** `src/load_raw_data.py` and `src/build_warehouse.py` use transactional `COPY` and `--rebuild` drop-cascade, which is safe for static full loads, but lacks:
   - An ingestion audit / **high-watermark** table (`etl_audit.pipeline_runs`) and **idempotent incremental** loading.
   - Structured Python `logging` and **retry/exponential backoff** for transient DB network failures.
   - Cloud object storage (**S3 Bronze Parquet**) export path for Databricks/PySpark Lakehouse & SAP BDC alignment.
5. **No UI End-to-End Automation:** Backend API and SQL warehouse tests are strong, but there is no headless **Selenium** E2E smoke test verifying Streamlit pages render cleanly against the live API.
6. **Health Endpoint Alignment:** `/health` is pure liveness and `/health/ready` checks PostgreSQL + Ollama—the original spec assumed `/health` checked DB directly. Kubernetes probes and CD smoke tests must map `/health` → `livenessProbe` and `/health/ready` → `readinessProbe`.

### 1.3 Summary of Major Upgrades Made
- Created [Business_Copilot_Cloud_DevOps_Build_Spec.md](Business_Copilot_Cloud_DevOps_Build_Spec.md) separating `[BASELINE DONE]` from `[PLANNED]` work, adding a Medallion (`Bronze/Silver/Gold`) + Cloud/Databricks/SAP BDC architecture section, Phase 2 Data Engineering rigor (watermarking, idempotency, retries, structured logging, S3 Bronze Parquet), blocking CI + Selenium E2E in Phase 3, and STAR resume templates + exact metrics tables.
- Created [study_notes.md](study_notes.md) mapping concepts, trade-offs, hands-on verification checkpoints, and a 60-second interview pitch to every phase.
- Created this living `report.md` to track alignment, verified runs, and risks/assumptions.

---

## 2. Alignment Checklist

| Requirement Area | Coverage in Spec & Study Notes | Current Baseline Status | Target Phase |
|---|---|---|---|
| **Cloud / Lakehouse Readiness** | S3 Bronze versioned bucket + Parquet export, RDS private subnets, EC2 + IAM profile, Databricks/PySpark parity & SAP BDC mapping | `[PLANNED]` (Local `raw`→`staging`→`analytics`/`ml` exists) | Phases 2, 4, 5, 8 |
| **Data Quality & Testing (Pytest + DQ + Selenium)** | 198 pytest tests exist (117 offline + 9 mechanics in CI); `src/warehouse_checks.py` (55 checks) + SQL validation; planned blocking `ruff`, watermark/retry tests, and Selenium UI smoke suite | `[PARTIAL — BASELINE EXISTS]` | Phases 2, 3 |
| **Security & Secrets Management** | `.env` git-ignored, `.env.example`, least-privilege DB roles (`api_reader`, `copilot_reader`, `bi_reader`), AST SQL validator, non-root containers, planned GitHub OIDC + EC2 IAM profile + K8s Secret template | `[PARTIAL — BASELINE EXISTS]` | Phases 1, 4, 5, 6 |
| **Observability & Logging** | FastAPI `X-Request-ID` + `logging_config.py`, `/health` & `/health/ready`; planned structured ETL logging, `etl_audit.pipeline_runs`, CloudWatch `awslogs` + alarm | `[PARTIAL — BASELINE EXISTS]` | Phases 2, 4, 5 |
| **Reproducibility & IaC** | `docker-compose.yml` exists; planned dependency pinning, Ubuntu clean-clone verification, modular `infra/terraform/`, local `kind` K8s manifests | `[PARTIAL — BASELINE EXISTS]` | Phases 0, 1, 5, 7 |
| **Study Notes & Interview Prep** | Phase-mapped concepts, trade-offs, hands-on checkpoints, and 60-second pitch in `study_notes.md` | `[DONE — DOC CREATED]` | Ongoing |
| **CV Metrics & STAR Templates** | Metrics capture table and 3 STAR bullet templates in `Business_Copilot_Cloud_DevOps_Build_Spec.md` (unfilled placeholders until measured) | `[DONE — TEMPLATE READY]` | After Phases 0–7 |

---

## 3. Execution Log

*(Update one row per completed task/phase. Never mark `PASS` without a real observed command/test run.)*

| Date | Phase | Task / Change | Verification Test Run | Status | Notes / Measured Metrics |
|---|---|---|---|---|---|
| 2026-12-17 | Audit | Repo baseline inspection & spec/notes/report creation | `pytest --collect-only -q`; file & workflow inspection | `BASELINE VERIFIED` | 198 total pytest tests collected (`tests/`); CI currently collects 117 offline + 9 mechanics; `Data/raw/` has 8 `.asc` files (`trans.asc` = 69,406,578 bytes); `requirements.lock.txt` stale (29 pkgs); `infra/`, `k8s/`, `docs/` absent |
| 2026-12-17 | Phase 0 | Baseline audit (`docs/audit.md`), upgraded spec, `study_notes.md`, `report.md` | `pytest --collect-only -q`; offline `pytest` (`-rs -q`) | `PARTIAL (STATIC/OFFLINE PASS)` | 198 total collected; offline run: **116 passed, 1 skipped in 8.90s**; PostgreSQL `:5432` offline and `docker`/`wsl` absent on host, so live ETL timing marked `PENDING` |
| 2026-12-17 | Phase 1 | Multi-stage `frontend.Dockerfile`, `.gitattributes` LF enforcement, pinned `requirements.backend/frontend/lock.txt`, `docs/linux-ops.md` | Offline `pytest` (`116 passed, 1 skipped`); CI `docker-smoke` triggered on push | `PASS (DOCKER COMPOSE VERIFIED 2026-12-18)` | Fixed `ALLOWED_ORIGINS` `NoDecode`, PG18→16 seed restore filter, and `pg_isready -h 127.0.0.1`; `db`/`api`/`frontend` all `(healthy)`, `/health`, `/health/ready`, `/analytics/summary`, and `/healthz` returned `HTTP 200` (`docs/evidence/linux-docker.md`) |
| 2026-12-17 | Phase 2 | `sql/00_create_etl_audit.sql`, `src/etl_utils.py`, `--incremental` idempotent loader, `src/export_bronze_parquet.py`, `tests/test_etl_rigor.py` | `pytest tests/test_etl_rigor.py -v` (`7 passed in 2.38s`); GitHub Actions `mechanics` job (`SUCCESS`) | `PASS (CI POSTGRES 16 VERIFIED)` | Double `--incremental` idempotency + `etl_audit.pipeline_runs` passed in CI `mechanics` (`docs/evidence/ci.md`) |
| 2026-12-17 | Phase 3 | Added `pyproject.toml`, fixed 18 `ruff` findings, removed `\|\| true` from `ruff check` in `ci.yml`, added `tests/e2e/test_ui_selenium.py` + `e2e-ui` CI job | `ruff check .`; offline `pytest`; GitHub Actions Run `#8` (`50090250439`) & `50231654207` | `PASS (ALL 5 CI JOBS SUCCESS)` | All 5 jobs (`Unit Tests & Lint`, `Pipeline Mechanics`, `Security & Secret Scan`, `Docker Build & Smoke Test`, `Selenium E2E UI Smoke Test`) passed in **2m 4s (124s)** (`docs/evidence/ci.md`) |
| YYYY-MM-DD | Phase 4 | Manual AWS (Billing alarm, VPC, EC2, RDS, S3, CloudWatch) | Public `/health/ready` + local `psql` timeout proof | `PLANNED` | Save screenshots in `docs/evidence/aws-manual/` |
| YYYY-MM-DD | Phase 5 | Modular Terraform (`infra/terraform/`) + CI `plan` | `terraform fmt/validate/plan/apply/destroy` | `PLANNED` | Save outputs in `docs/evidence/terraform/` |
| YYYY-MM-DD | Phase 6 | `.github/workflows/deploy.yml` (OIDC → ECR → EC2 SSM) | Merge to `main` + `/health/ready` smoke test | `PLANNED` | Record real end-to-end CD duration |
| YYYY-MM-DD | Phase 7 | Local Kubernetes (`k8s/` on `kind`/`minikube`) | `kubectl apply -f k8s/`; `kubectl delete pod` recovery | `PLANNED` | Save `kubectl get pods` output |
| YYYY-MM-DD | Phase 8 | `docs/networking.md` (+ optional Databricks parity / Makefile) | `dig`, `curl -v`, `ss -tulpn`, `traceroute` | `PLANNED` | Capture real request path outputs |

---

## 4. Open Risks & Assumptions

1. **AWS Free Tier & Billing Risk:**
   - *Assumption:* Student has an AWS account eligible for Free Tier (`t2.micro`/`t3.micro` EC2, `db.t3.micro`/`db.t4g.micro` RDS 750 hrs/mo, 20 GB gp2/gp3 RDS, 5 GB S3), or is aware of per-hour costs if outside the 12-month Free Tier window.
   - *Mitigation:* Set AWS Budget + CloudWatch billing alarm (`>$1`) **before** launching EC2/RDS; **do not** provision a NAT Gateway (`~$32/mo`) or AWS EKS (`~$72/mo`); always run `terraform destroy` when idle.
2. **Host OS vs. Target Linux Runtime:**
   - *Assumption:* Local development runs on Windows PowerShell (`.venv`), while Docker containers and AWS EC2 target Ubuntu Linux.
   - *Risk:* Line endings (`CRLF` vs. `LF`) in `user_data.sh` or shell scripts can break Linux execution; verify WSL2/Ubuntu execution and `.gitattributes` / `LF` line endings in Phase 1.
3. **Local Berka Raw Files & Git Hygiene:**
   - *Verified:* `Data/raw/` is present locally (`trans.asc` ~66.2 MiB) and must remain git-ignored (`Data/` / large dumps) or stored privately in S3, while CI uses `tests/fixtures/make_mini_berka.py` for fast synthetic mechanics tests.
4. **LLM Availability in Cloud / CI:**
   - *Assumption:* Local Ollama (`mistral`) will **not** run on a `t2.micro`/`t3.micro` EC2 instance (insufficient RAM/CPU).
   - *Mitigation:* Confirm FastAPI Copilot operates cleanly in deterministic SQL/RAG mode when `llm_reachable` is `false` in `/health/ready` (so `/health/ready` still returns `200` when PostgreSQL is healthy and Ollama is absent).
5. **Selenium Headless Browser Dependencies in CI:**
   - *Risk:* Headless Chrome/Chromium + Chromedriver version mismatches can make Selenium tests flaky in CI.
   - *Mitigation:* Use Selenium 4's built-in Selenium Manager or `ubuntu-latest`'s preinstalled Chrome/chromedriver with explicit waits (`WebDriverWait`), testing critical page-render smoke paths only.
