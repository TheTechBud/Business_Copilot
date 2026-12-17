# Business Copilot: Cloud, Data Engineering & DevOps Build Spec

**Repository:** `github.com/TheTechBud/Business_Copilot`  
**Target Roles:** Entry-Level Data Engineer | Cloud / Forward Deployed Engineer (AWS)  
**Core Stack:** Python 3.12, SQL, PostgreSQL 16, Pandas, FastAPI, Streamlit, Docker, GitHub Actions (OIDC), AWS (VPC, EC2, RDS, S3, IAM, CloudWatch), Terraform, Kubernetes (local `kind`/`minikube`), plus Databricks/PySpark & SAP Business Data Cloud (BDC) architectural alignment.

---

## 0. Engineering Rules & Honesty Guardrails

1. **Adapt to the real codebase, never assume.** Verify existing files (`src/`, `sql/`, `backend/`, `docker/`, `.github/workflows/ci.yml`, `tests/`) before editing. Items marked `[BASELINE DONE]` exist today; items marked `[PLANNED]` are unbuilt targets.
2. **No fabricated benchmarks or credentials.** Every metric (row counts, ETL durations, test counts, CI runtimes, AWS costs) must come from a real run saved in `docs/evidence/`. Leave `{PLACEHOLDER}` tokens unfilled until measured.
3. **No secrets in git.** Use `.env` (git-ignored), `.env.example`, GitHub Actions OIDC, and least-privilege IAM roles (`api_reader`, `copilot_reader`, `bi_reader`, EC2 instance profile). Never commit AWS keys or passwords.
4. **Stay inside the AWS Free Tier.** Configure a billing alarm + budget before provisioning compute/RDS. Avoid paid NAT Gateways (`~$32/mo`) for this portfolio build; document the `terraform destroy` teardown path.
5. **Explainable commits.** Work one phase per branch/PR with small, clear commits and update `study_notes.md` and `report.md` after each phase.

---

## 1. End-to-End Architecture & Cloud / Lakehouse Alignment

### 1.1 Medallion + Cloud Serving Architecture

This project upgrades a local layered PostgreSQL warehouse into a cloud-ready, observable **Medallion Data Platform + Guarded AI Serving Stack**:

```mermaid
flowchart LR
    subgraph Source_Bronze ["1. Ingestion & Bronze Layer"]
        RawFiles["Berka Raw Files (.asc)\nData/raw/"] -->|"Upload / Sync [PLANNED]"| S3Bronze["AWS S3 Bronze Bucket\ns3://bic-data-lake/bronze/ (Parquet/Raw)"]
        RawFiles -->|"COPY + Schema/Watermark Check"| PGRaw["PostgreSQL raw schema\n(8 source tables, immutable)"]
        S3Bronze -.->|"Optional Parity Track [PLANNED]"| Dbx["Databricks / PySpark\n(Delta Lake Bronze -> Silver -> Gold)"]
    end

    subgraph Silver_Gold ["2. Silver & Gold Warehouse (RDS PostgreSQL 16)"]
        PGRaw -->|"sql/04_create_staging.sql"| PGSilver["Silver: staging schema\n(Decoded, typed, NULL-normalized)"]
        PGSilver -->|"sql/06_create_analytics.sql"| PGGold["Gold: analytics schema\n(Star Schema: 2 Facts, 4 Dims)"]
        PGSilver -->|"src/train_loan_risk.py & build_segments.py"| PGML["Gold: ml schema\n(Risk Deciles & RFM Segments)"]
    end

    subgraph Serving_Obs ["3. Serving, Quality & Cloud Ops"]
        PGGold & PGML -->|"Read-only pools (5s-10s timeout)"| API["FastAPI Backend (:8000)\n/health & /health/ready + X-Request-ID"]
        API --> UI["Streamlit Dashboard (:8501)\n+ Selenium E2E Smoke Tests [PLANNED]"]
        API -->|"awslogs driver [PLANNED]"| CW["AWS CloudWatch\nLogs + Metric/CPU Alarms"]
    end
```

### 1.2 Cloud, Databricks & SAP Business Data Cloud (BDC) Alignment

| Architecture Concept | How Business Copilot Implements It | Cloud / Lakehouse / SAP BDC Mapping |
|---|---|---|
| **Bronze (Raw)** | `raw` schema (8 tables, exact source strings/YYMMDD ints) + planned S3 versioned bucket (`bronze/`) | S3 object storage landing zone / Databricks Delta Bronze / SAP BDC Data Lake Files |
| **Silver (Cleaned)** | `staging` schema (`04_create_staging.sql`: decodes Czech birth numbers, `k_symbol`, `?`→`NULL`, typed dates/numerics) | Databricks Silver Delta tables / SAP Datasphere Inbound & Harmonization Layer |
| **Gold (Consumption)** | `analytics` star schema (`fact_transactions`, `fact_loans`, 4 dims) + `ml` schema + `copilot/semantic_layer.md` | Gold Serving Layer / SAP BDC Governed Data Products & Analytical Models |
| **Governance & RBAC** | `src/create_db_roles.py` (`api_reader`, `copilot_reader`, `bi_reader`), AST SQL allowlist (`copilot/validator.py`) | Least-privilege IAM roles, Unity Catalog / SAP BDC Space & Data Access Controls |
| **Secrets & Auth** | `.env` locally; GitHub Actions **OIDC** + EC2 IAM Instance Profile + K8s `Secret` templates | Zero long-lived credentials in CI/CD or compute nodes |

---

## 2. Phased Execution Plan & Exit Criteria

### Phase 0: Baseline Audit & Reproducibility `[PARTIAL — STATIC AUDIT DONE, LIVE DB TIMING PENDING]`
**Goal:** Document the verified current state of the repository before changing infrastructure or pipeline code.
- `[DONE]` Created `docs/audit.md` documenting:
  - Entry points & ports: FastAPI (`backend/app/main.py`, `:8000`), Streamlit (`frontend/app.py`, `:8501`), ETL scripts (`src/load_raw_data.py`, `src/build_warehouse.py`, `src/create_db_roles.py`, `src/train_loan_risk.py`, `src/build_segments.py`).
  - Existing Docker & Compose setup (`docker/backend.Dockerfile`, `docker/frontend.Dockerfile`, `docker-compose.yml`).
  - Existing CI workflow (`.github/workflows/ci.yml`) and test inventory (**198** collected pytest tests in `tests/`; **116 passed, 1 skipped in 8.90s** measured offline).
  - Dependency pinning audit (`requirements.txt`, `requirements.backend.txt`, `requirements.frontend.txt` unpinned; stale `requirements.lock.txt`).
- `[PENDING LIVE DB]` Full-dataset ETL run time and live schema row counts (requires starting local PostgreSQL 18 or Docker).

**Exit Criteria:**
- [x] `docs/audit.md` committed with verified static/offline audit metrics.
- [ ] Live ETL runtime and schema row counts appended to `docs/audit.md` and `report.md`.

---

### Phase 1: Linux, Container Hardening & Dependency Pinning `[PARTIAL — HARDENED ON REPO, UBUNTU/DOCKER VERIFY PENDING]`
**Already in repo `[BASELINE DONE]`:**
- `docker/backend.Dockerfile`: multi-stage `python:3.12-slim` build, non-root `appuser`, `HEALTHCHECK` on `:8000/health`.
- `docker/frontend.Dockerfile`: multi-stage `python:3.12-slim` build, non-root `appuser`, `HEALTHCHECK` on `:8501/healthz`.
- `docker-compose.yml`: `db` (`postgres:16-alpine`), `api`, `frontend`, named volume `postgres_data`, healthcheck-gated `depends_on`, `restart: unless-stopped`.
- `backend/app/routers/health.py`: `/health` (liveness) and `/health/ready` (DB pool + Ollama readiness, returns `503` if DB is unreachable).
- `.gitattributes`: enforces `LF` line endings for `.sh`, `.sql`, `.py`, and `.yml` files.
- `requirements.backend.txt`, `requirements.frontend.txt`, and `requirements.lock.txt`: pinned to verified package versions.
- `docs/linux-ops.md`: operational Linux diagnostic command reference (`systemctl`, `journalctl`, `ss`, `curl`, `ps`, `top`, `df`, `chmod`/`chown`, `ssh`, `scp`).

**Remaining Tasks `[PLANNED]`:**
- Test clean-clone `docker compose up --build` in an **Ubuntu (WSL2 or VM)** Linux shell using only `.env` copied from `.env.example` (blocked on current Windows host because `docker` and `wsl` are not installed; GitHub Actions `docker-smoke` verifies both Docker builds on `ubuntu-latest`).

**Exit Criteria:**
- [ ] `docker compose up --build -d` reaches `(healthy)` on `db`, `api`, and `frontend` from a clean clone on Ubuntu/WSL2.
- [ ] `curl -f http://localhost:8000/health/ready` returns `200` with `"database": "ok"`.
- [ ] Terminal screenshot/output saved in `docs/evidence/linux-docker.md` (or `.png`).

---

### Phase 2: Data Engineering Pipeline Rigor (Idempotency, Watermarking, Retries & DQ) `[PLANNED]`
**Goal:** Upgrade the batch ETL (`src/`) from a one-shot/full-drop script into a resilient, observable, incremental-capable data pipeline.
- **Ingestion Metadata & Watermarking (`etl_audit.pipeline_runs`):**
  - Create `sql/00_create_etl_audit.sql` tracking `run_id`, `pipeline_name`, `started_at`, `finished_at`, `status`, `watermark_value` (e.g., max `trans.date` / `loan.date`), `rows_extracted`, `rows_loaded`, `error_message`.
  - Add `--incremental` mode to `src/load_raw_data.py` (or a dedicated incremental loader module) using high-watermark filtering + `ON CONFLICT (trans_id) DO NOTHING` / staging merge so re-runs are **idempotent** (zero duplicate rows).
- **Schema Validation & Data Quality Gates:**
  - Validate column names, data types, nullability, and expected value domains *before* DB commit (fail-fast with row/column context, extending `src/load_raw_data.py` + `src/warehouse_checks.py`).
  - Add automated post-load DQ checks verifying row-count thresholds, balance reconciliation, zero untranslated codes, and no future-date leakage.
- **Structured Logging & Retry Mechanisms:**
  - Replace `print()` calls in `src/load_raw_data.py` and `src/build_warehouse.py` with Python `logging` emitting structured timestamped records (and JSON option for CloudWatch).
  - Add bounded exponential-backoff retry (`max_attempts=3`) for transient PostgreSQL connection errors (`psycopg.OperationalError`) while never retrying deterministic schema/data errors.
- **Cloud Storage Hook (S3 Bronze Ready):**
  - Add an optional `--export-bronze-s3` / local Bronze Parquet export utility (`src/export_bronze_parquet.py`) partitioning raw tables by ingestion date/year so the pipeline produces lakehouse-ready Parquet files for S3 & Databricks.

**Exit Criteria:**
- [ ] Running the incremental loader twice consecutively produces **0 duplicate rows** and records two clean `SUCCESS` entries in `etl_audit.pipeline_runs`.
- [ ] Unit tests cover watermark advancement, idempotent re-run, schema mismatch rejection, and transient-error retry behavior.

---

### Phase 3: Automated Testing, Selenium E2E & Blocking CI `[PARTIAL — BASELINE EXISTS]`
**Already in repo `[BASELINE DONE]`:**
- `.github/workflows/ci.yml` runs 4 jobs: `unit-tests` (117 offline tests), `mechanics` (Postgres 16 service container + mini-Berka fixture + 9 tests in `tests/test_pipeline_mechanics.py`), `security` (`pip-audit` + tracked-secret check), and `docker-smoke`.

**Remaining Tasks `[PLANNED]`:**
- **Make quality gates blocking in `ci.yml`:** Remove `|| true` from `ruff check` (fix any lint violations first) and configure `pip-audit` with an explicit policy.
- **Expand Data Quality & ETL unit tests:** Add tests for Phase 2 watermarking, idempotency, retries, and Bronze Parquet schema validation.
- **Selenium E2E Smoke Suite (`tests/e2e/test_ui_selenium.py`):**
  - Add headless Chrome/Chromium Selenium tests verifying the Streamlit app loads (`Dashboard`, `Customers`, `Loan Risk`, `Copilot`), key KPI metrics render from the FastAPI backend, and no Streamlit exception tracebacks appear on screen.
  - Run in CI against the live Docker Compose stack (or backgrounded FastAPI + Streamlit) on pull requests.
- Capture real test count and CI wall-clock duration in `docs/evidence/ci.md`, including one screenshot of a deliberately failing PR and its passing fix.

**Exit Criteria:**
- [ ] `ruff check` passes with exit code `0` (no `|| true`).
- [ ] Offline `pytest` + `mechanics` + Selenium E2E smoke tests all pass in GitHub Actions.
- [ ] Fail → Fix PR evidence captured in `docs/evidence/ci.md`.

---

### Phase 4: Manual AWS Deployment & Lakehouse Storage `[PLANNED]`
**Goal:** Build and verify every AWS resource manually first (Console/CLI) before automating with Terraform.
1. **Account Security & Cost Guardrails:** Enable MFA on IAM user (zero root usage); create AWS Budget (`$5` threshold) + CloudWatch Billing Alarm (`>$1` warning).
2. **Networking (VPC):**
   - Custom VPC (e.g., `10.0.0.0/16`) with 1+ Public Subnet (EC2) + 2 Private Subnets across 2 AZs (RDS subnet group requirement), Internet Gateway, and route tables. **No NAT Gateway** (avoids hourly/per-GB charges).
3. **Least-Privilege Security Groups:**
   - `sg-bic-ec2`: Inbound TCP `22` (your `/32` IP only), `80`/`443` or `8000`/`8501` for demo access.
   - `sg-bic-rds`: Inbound TCP `5432` **only from `sg-bic-ec2`** (no `0.0.0.0/0`).
4. **S3 Data Lake & Backup Bucket:**
   - Private, versioned S3 bucket (`bic-data-lake-<account>`) with `bronze/` (raw `.asc` / Parquet), `backups/` (`pg_dump` snapshots), and lifecycle transition/expiration rules.
5. **RDS PostgreSQL (Free Tier):** Deploy `db.t3.micro` / `db.t4g.micro` in private subnets (`PubliclyAccessible = false`); run schema creation + ETL from EC2.
6. **EC2 (`t2.micro` / `t3.micro`, Ubuntu 24.04/22.04):** Attach least-privilege IAM Instance Profile (S3 bucket read/write for `bronze/` & `backups/`, ECR pull, CloudWatch Logs write); install Docker + Compose; run stack connected to RDS.
7. **CloudWatch Observability:** Configure `awslogs` Docker logging driver shipping `api` and `frontend` logs to `/bic/prod/api` and `/bic/prod/frontend`; create 1 CloudWatch Alarm (EC2 CPU > 80% or API 5xx metric filter).
8. **Architecture Documentation:** Create `docs/aws-architecture.md` with Mermaid diagram and component rationale; save screenshots in `docs/evidence/aws-manual/`.

**Exit Criteria:**
- [ ] Public app URL responds with live RDS-backed data (`/health/ready` returns `200`).
- [ ] Direct `psql` connection to RDS endpoint from local laptop times out (proving private subnet + SG isolation).
- [ ] CloudWatch displays container logs and active alarm state.

---

### Phase 5: Infrastructure as Code with Terraform `[PLANNED]`
**Goal:** Codify Phase 4 reproducibly in `infra/terraform/`.
- Modular layout under `infra/terraform/`:
  - `modules/network/` (VPC, public/private subnets, IGW, route tables, SGs)
  - `modules/storage/` (S3 Bronze/Backup bucket, versioning, public access block, lifecycle)
  - `modules/database/` (DB subnet group, RDS PostgreSQL free-tier instance)
  - `modules/compute/` (IAM role/instance profile, EC2 instance, `user_data.sh` installing Docker & starting app)
  - `modules/monitoring/` (CloudWatch log groups, metric filters, alarms)
  - Root `main.tf`, `variables.tf`, `outputs.tf`, `versions.tf`, `.terraform.lock.hcl` (committed).
- State management: S3 remote state + locking (`use_lockfile = true` or DynamoDB), or documented local state if bootstrap bucket is torn down.
- CI integration: Add `terraform-check` job to `ci.yml` running `terraform fmt -check`, `terraform validate`, and `terraform plan` (never auto-`apply`).
- Document apply, drift check, and full teardown in `docs/terraform.md`; save `plan`/`apply`/`destroy` outputs in `docs/evidence/terraform/`.

**Exit Criteria:**
- [ ] Clean `terraform apply` builds the full stack and passes `/health/ready`.
- [ ] `terraform destroy` cleanly deletes all billable resources with zero orphan volumes/instances.

---

### Phase 6: Automated CD with GitHub Actions + AWS OIDC `[PLANNED]`
**Goal:** Zero-key automated deployment pipeline on push to `main`.
- Configure AWS IAM OIDC Identity Provider for `token.actions.githubusercontent.com` and an IAM Role scoped strictly to `repo:TheTechBud/Business_Copilot:ref:refs/heads/main`. **Zero stored `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` secrets.**
- Create `.github/workflows/deploy.yml`:
  1. Authenticate via `aws-actions/configure-aws-credentials@v4` (OIDC).
  2. Build & tag backend/frontend Docker images with `${{ github.sha }}` and push to **Amazon ECR**.
  3. Trigger EC2 pull & `docker compose up -d` via **AWS SSM Run Command** (preferred, avoids opening port 22 to GitHub runner IPs) or scoped SSH.
  4. Run post-deploy smoke test against `/health` and `/health/ready`; fail workflow if non-200.
- Document tag-based rollback procedure (`docker compose` redeploy of previous `sha` tag) in `docs/deploy-runbook.md`.

**Exit Criteria:**
- [ ] Merging a verified commit to `main` deploys automatically via OIDC and passes `/health/ready`.
- [ ] Real end-to-end CI+CD duration recorded in `docs/evidence/ci.md` and `report.md`.

---

### Phase 7: Local Kubernetes Orchestration (`kind` / `minikube`) `[PLANNED]`
**Goal:** Prove container orchestration fluency without incurring AWS EKS control-plane costs (`~$72/mo`).
- Create `k8s/` manifests:
  - `namespace.yaml`
  - `configmap.yaml` (non-sensitive settings: `APP_ENV`, `API_BASE_URL`, `LOG_LEVEL`)
  - `secret.example.yaml` (template only — real `Secret` applied imperatively or via `.env`, never committed)
  - `postgres-statefulset.yaml` (or `Deployment` + `PVC` for local cluster)
  - `api-deployment.yaml` & `api-service.yaml` (with `livenessProbe` on `/health`, `readinessProbe` on `/health/ready`, CPU/memory `requests` and `limits`)
  - `frontend-deployment.yaml` & `frontend-service.yaml` (`NodePort` or `Ingress`)
- Document startup, debugging (`kubectl get/describe/logs/exec`), and self-healing pod-deletion test in `docs/kubernetes.md`.

**Exit Criteria:**
- [ ] `kubectl apply -f k8s/` brings all pods to `Running` (`1/1 Ready`).
- [ ] Deleting an API pod triggers automatic replacement by the Deployment ReplicaSet with zero manual intervention.

---

### Phase 8: Networking Deep Dive & Optional Lakehouse Parity `[PLANNED]`
- **Networking Write-up (`docs/networking.md`):** Trace a request end-to-end (DNS → TCP 3-way handshake → TLS/HTTP → EC2 Security Group → FastAPI → Private RDS `5432` → response), explain public vs. private subnets, IGW vs. NAT cost trade-off, SG vs. NACL, project CIDR math, and `dig`/`nslookup`/`curl -v`/`ss -tulpn`/`traceroute` outputs.
- **Optional Databricks / PySpark Parity Track (`databricks/`):** PySpark notebook/script reading `bronze/*.parquet` from S3 (or local `Data/raw`) and reproducing Silver + Gold KPI tables in Delta format to demonstrate Spark + SQL parity alongside PostgreSQL.
- **Optional Operational Convenience:** Root `Makefile` (`make up`, `make test`, `make dq`, `make deploy`).

---

## 3. Resume-Ready Deliverables & Metrics Capture

### 3.1 Measured Metrics to Capture After Completion
*(Do NOT put these on a CV until verified in `docs/evidence/` and `report.md`.)*

| Metric | Where Measured | Placeholder |
|---|---|---|
| Total source rows & Gold Star Schema rows | `docs/audit.md` / `sql/02_verify_raw_load.sql` | `{RAW_ROWS}` / `{GOLD_ROWS}` |
| Full vs. Incremental ETL runtime | `etl_audit.pipeline_runs` | `{FULL_ETL_SEC}s` / `{INCR_ETL_SEC}s` |
| Automated test count (Pytest + DQ + Selenium) | `ci.yml` summary | `{N_TESTS}` tests (`{PASS_PCT}%` pass) |
| CI/CD end-to-end pipeline duration (lint → deploy) | GitHub Actions `deploy.yml` | `{CI_CD_MIN}` minutes |
| API `/health/ready` & KPI endpoint p95 latency | `curl` / smoke benchmark | `{P95_MS}` ms |
| AWS Free-Tier monthly cost check | AWS Billing / Cost Explorer | `${AWS_COST}/mo` |

### 3.2 STAR-Formatted Resume Bullet Templates
*(Replace `{...}` ONLY with verified numbers after completing the corresponding phase.)*

1. **Data Engineering & Pipeline Reliability (Phases 0–3):**
   - **S/T:** Upgraded a banking analytics warehouse (`{RAW_ROWS}` transactions) to production-grade Medallion standards (Bronze `raw` → Silver `staging` → Gold `analytics`/`ml`) to support credit-risk scoring and BI serving.
   - **A:** Implemented high-watermark incremental loading, idempotent upserts, exponential-backoff retries, structured logging, and `{N_DQ}` automated SQL/Pytest data quality + Selenium E2E checks gated in GitHub Actions.
   - **R:** Cut incremental batch runtimes to `{INCR_ETL_SEC}s` (vs. `{FULL_ETL_SEC}s` full rebuild) with `{PASS_PCT}%` test pass rate and zero duplicate-row regressions.

2. **Cloud Architecture & Terraform IaC (Phases 4–5):**
   - **S/T:** Needed an isolated, reproducible AWS environment for containerized FastAPI, Streamlit, and PostgreSQL workloads within free-tier budget limits.
   - **A:** Provisioned a custom VPC (public compute subnet, private DB subnets), least-privilege Security Groups, EC2, RDS PostgreSQL, versioned S3 Bronze/backup storage, and CloudWatch alarms via modular Terraform (`fmt`/`validate`/`plan` in CI).
   - **R:** Achieved repeatable one-command environment provisioning/teardown (`terraform apply`/`destroy`) while blocking all public internet access to RDS and keeping spend at `${AWS_COST}/mo`.

3. **DevOps CI/CD (OIDC), Observability & Kubernetes (Phases 1, 6, 7):**
   - **S/T:** Eliminated manual server deployments and static cloud credentials across multi-container Python services.
   - **A:** Hardened multi-stage non-root Docker images with `/health/ready` probes, built an OIDC-authenticated GitHub Actions → ECR → EC2 (SSM) pipeline, shipped logs to CloudWatch, and authored local Kubernetes manifests (`Deployment`, `Service`, `ConfigMap`, probes) tested on `kind`.
   - **R:** Automated lint (`ruff`), `{N_TESTS}` tests, container build, and zero-key AWS deployment in `{CI_CD_MIN}` minutes with verified pod self-healing.
