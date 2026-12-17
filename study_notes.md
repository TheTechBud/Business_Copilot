# Business Copilot: Engineering Study Notes & Interview Prep Guide

Mapped directly to the phases and technologies in [Business_Copilot_Cloud_DevOps_Build_Spec.md](Business_Copilot_Cloud_DevOps_Build_Spec.md). Use this guide to understand *why* each engineering pattern exists, explain architectural trade-offs in interviews, and run hands-on verification experiments.

---

## Phase 0 & 1: Medallion Architecture, Linux & Container Hardening

### 1. Medallion Architecture (`raw` / Bronze → `staging` / Silver → `analytics` & `ml` / Gold)
- **Why this matters:** Mixing raw file parsing, business decoding (like Czech birth numbers and `?` → `NULL`), and BI star-schema joins into one script makes debugging and reprocessing painful. Separating layers guarantees **raw immutability** (Bronze), **conformed/cleaned entities** (Silver), and **query-optimized dimensional models & ML features** (Gold).
- **Key trade-offs:**
  - *PostgreSQL layered schemas (`raw`/`staging`/`analytics`) vs. S3 + Delta Lake (Databricks):* PostgreSQL gives ACID transactions, foreign keys, and sub-second BI/API queries on a ~150 MB dataset with zero cluster startup overhead. S3 + Delta Lake scales horizontally to terabytes/petabytes and decouples compute from storage, which is why Phase 2 adds an S3 Bronze Parquet export path.
  - *SAP Business Data Cloud (BDC) connection:* The Bronze/Silver/Gold + `copilot/semantic_layer.md` + RBAC reader roles pattern mirrors how SAP Datasphere / SAP BDC separates raw ingestion, harmonization, and governed business data products.
- **Hands-on checkpoints:**
  1. Read `sql/04_create_staging.sql` and trace how `raw.client.birth_number` is decoded into birth date and gender—why is that transformation in Silver (`staging`) instead of Gold (`analytics`)?
  2. Run `python src/build_warehouse.py` (without `--rebuild`) and observe that it opens a `read_only = True` transaction. Why is read-only default behavior important in production scripts?

### 2. Containers, Non-Root Users & Health Probes
- **Why this matters:** Running processes as `root` inside a container violates least privilege—a container breakout gives host-level `root`. Multi-stage builds (`docker/backend.Dockerfile`) drop build tools (`gcc`, `libpq-dev`) from the final runtime image, shrinking attack surface and image size. Separate **liveness** (`/health`) and **readiness** (`/health/ready`) endpoints prevent orchestrators from restarting an app just because the database is temporarily warming up, while stopping traffic until DB connectivity is healthy.
- **Key trade-offs:**
  - *Multi-stage `python:3.12-slim` vs. `alpine`:* `slim` (Debian) uses `glibc`, avoiding slow source compiles of `pandas`/`numpy`/`scikit-learn`/`psycopg` wheels that `alpine` (`musl`) often triggers.
  - *Pinned lockfiles vs. unpinned `requirements.txt`:* Unpinned dependencies cause "works on my machine" CI drift; pinning exact hashes/versions makes Docker builds reproducible.
- **Hands-on checkpoints:**
  1. Exec into the running backend container (`docker exec -it bic-api id`) and verify `uid=1000(appuser)` rather than `uid=0(root)`.
  2. Stop only the `db` container (`docker compose stop db`) and curl `/health` vs. `/health/ready`. Observe `/health` returns `200` (process alive) while `/health/ready` returns `503` (not ready to serve DB queries).

---

## Phase 2: Data Engineering Rigor (Idempotency, Watermarking, Retries & DQ)

### 1. Idempotency & High-Watermark Incremental Loading
- **Why this matters:** Pipelines fail partway through due to network blips or restarts. An **idempotent** pipeline produces the exact same target state whether run once or ten times. **High-watermarking** (tracking the latest processed `date` or `trans_id` in `etl_audit.pipeline_runs`) avoids reprocessing 1M+ historical rows on every run.
- **Key trade-offs:**
  - *Full `DROP/REBUILD` (`--rebuild`) vs. Incremental Watermark + `ON CONFLICT`:* Full rebuilds are simple and guarantee consistency when business logic changes, but don't scale as data grows. Incremental watermarking scales to millions of daily rows, at the cost of needing late-arriving-data lookback windows and upsert/dedup logic.
  - *PostgreSQL `COPY` vs. `pandas.to_sql(method="multi")`:* As documented in `src/load_raw_data.py`, `COPY` streams rows directly without hitting PostgreSQL's 65,535 bind-parameter limit and is an order of magnitude faster.
- **Hands-on checkpoints:**
  1. Corrupt one row in a temporary copy of a `.asc` fixture and run `src/load_raw_data.py`—verify the entire transaction rolls back and zero partial rows are committed.
  2. Run the planned `--incremental` load twice on the same batch and query `SELECT COUNT(*)` plus `etl_audit.pipeline_runs` to confirm zero duplicates.

### 2. Schema Validation, Automated Data Quality & Retries
- **Why this matters:** Silent bad data (e.g., `?` strings in numeric columns, future-dated transactions leaking into ML loan features) breaks downstream models and executive trust. Meanwhile, cloud networks have brief transient blips—retrying *only* transient connection errors (`OperationalError`) with exponential backoff prevents flaky failures, while failing fast on schema violations prevents infinite retry loops on bad files.
- **Key trade-offs:**
  - *Fail-fast schema checks vs. Dead-Letter Queue (DLQ):* Banking/financial warehouses typically fail fast on corrupt schemas (as `load_raw_data.py` does) so numbers never silently skew; high-volume event streams (Kafka/S3) often route malformed records to a DLQ for later inspection.
- **Hands-on checkpoints:**
  1. Check `tests/test_features.py` (`test_future_and_same_day_transactions_do_not_change_features`)—explain why temporal leakage is one of the deadliest bugs in credit-risk ML pipelines.

---

## Phase 3: CI/CD Quality Gates & Automated Testing (Pytest + Ruff + Selenium)

### 1. Blocking CI & Layered Testing Pyramid
- **Why this matters:** A linter or vulnerability scanner with `|| true` gives a false sense of security because failing checks still show a green checkmark. A proper testing pyramid combines fast offline **unit tests** (SQL validator, feature leakage, grounding), **service-container integration tests** (real PostgreSQL 16 in GitHub Actions `mechanics` job), and **end-to-end UI tests** (Selenium verifying Streamlit + FastAPI integration).
- **Key trade-offs:**
  - *Mocked DB unit tests vs. PostgreSQL service container in CI:* Mocks run in milliseconds, but miss SQL syntax quirks, schema constraint violations, and psycopg type decoding. Running both gives speed *and* real Postgres confidence.
  - *Selenium headless UI smoke tests vs. API contract tests alone:* API tests prove JSON contracts work, but Selenium catches broken Streamlit page imports, API URL mismatches, and runtime UI exceptions. Keep Selenium focused on critical smoke paths so CI stays fast and non-flaky.
- **Hands-on checkpoints:**
  1. Inspect `.github/workflows/ci.yml` and identify why `unit-tests` ignores `tests/test_warehouse.py` while `mechanics` generates `mini_berka` fixtures.
  2. Deliberately break a rule in a feature branch (e.g., an unused import or failing assertion) to verify CI blocks merge when `|| true` is removed.

---

## Phase 4 & 8: AWS Cloud Architecture, IAM & Networking

### 1. VPC Subnets, Security Groups vs. NACLs & Cost Control
- **Why this matters:** Placing RDS in **private subnets** with no public IP and restricting port `5432` strictly to the EC2 Security Group ensures even a leaked DB password cannot be attacked directly from the internet.
- **Key trade-offs:**
  - *Public EC2 + Private RDS (No NAT Gateway) vs. Private EC2 + ALB + NAT Gateway:* In enterprise production, EC2 sits in private subnets behind an Application Load Balancer (ALB) and uses a NAT Gateway for outbound updates. For a free-tier portfolio, a NAT Gateway costs `~$32/month` plus data fees, so placing EC2 in a public subnet with strict inbound SG rules (`22` from your `/32` IP + app port) keeps RDS completely private at `$0` extra networking cost.
  - *Security Groups (Stateful) vs. Network ACLs (Stateless):* Security Groups evaluate allow rules at the ENI/instance level and automatically allow return traffic; NACLs evaluate allow/deny rules at the subnet boundary and require explicit ephemeral-port (`1024–65535`) return rules.
- **Hands-on checkpoints:**
  1. From your local machine, attempt `psql -h <rds-endpoint> -U postgres` and confirm it times out (do not open `5432` to `0.0.0.0/0`).
  2. Trace `curl -v http://<ec2-ip>:8000/health/ready` and verify DNS/TCP/HTTP headers (`X-Request-ID`) and `ss -tulpn` on the EC2 host.

### 2. S3 Lakehouse Storage, IAM Least Privilege & CloudWatch
- **Why this matters:** Separating raw/backup storage (S3) from compute (EC2) means destroying or replacing an EC2 instance never loses raw data or DB backups. Attaching an **IAM Instance Profile** to EC2 gives temporary rotating credentials via IMDSv2 instead of storing `.aws/credentials` files on disk.
- **Key trade-offs:**
  - *CloudWatch `awslogs` driver vs. logging only to container stdout:* Container stdout disappears if an EC2 instance terminates; shipping structured logs (with `request_id`) to CloudWatch Logs preserves audit trails and enables metric alarms.

---

## Phase 5 & 6: Terraform IaC & GitHub Actions OIDC CD

### 1. Declarative Infrastructure & State Locking
- **Why this matters:** Click-ops in the AWS Console cannot be code-reviewed, versioned, or torn down reliably. **Terraform** tracks real-world resources in a state file (`terraform.tfstate`) so `terraform plan` detects configuration drift and `terraform destroy` eliminates surprise AWS bills.
- **Key trade-offs:**
  - *Remote S3 state + locking vs. local `terraform.tfstate`:* Local state risks overwriting changes if two engineers (or CI + laptop) run `apply` concurrently, and exposes state locally. Remote S3 state with locking prevents concurrent corruption and allows CI to run `terraform plan` safely on PRs.
- **Hands-on checkpoints:**
  1. Change a tag or SG rule manually in the AWS Console and run `terraform plan`—observe how Terraform detects **drift** and proposes restoring the declared state.

### 2. Keyless Deployment with GitHub OIDC
- **Why this matters:** Static `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` secrets in GitHub never expire automatically and are a major breach vector. With **OIDC**, GitHub mints a short-lived signed JWT per workflow run (`repo:TheTechBud/Business_Copilot:ref:refs/heads/main`), and AWS STS exchanges it for temporary credentials scoped to one IAM Role.
- **Key trade-offs:**
  - *AWS SSM Run Command vs. SSH from GitHub Actions:* SSH requires opening port `22` to broad GitHub runner IP ranges (or dynamic firewall punching). SSM works over an outbound agent connection from EC2 with zero inbound SSH ports needed.

---

## Phase 7: Local Kubernetes (`kind` / `minikube`)

### 1. Declarative Pods, Probes & Resource Limits
- **Why this matters:** Docker Compose manages containers on a *single host*; Kubernetes schedules containers across nodes, restarts unhealthy pods (`livenessProbe`), gates Service routing (`readinessProbe`), and enforces CPU/memory `requests` and `limits` so one runaway query doesn't starve the node.
- **Key trade-offs:**
  - *Local `kind`/`minikube` vs. AWS EKS:* EKS control planes cost `~$72/month` even with zero traffic. Running the exact same Kubernetes manifests (`Deployment`, `Service`, `ConfigMap`, `Secret` template) on local `kind` demonstrates identical K8s skills at `$0` cost.
- **Hands-on checkpoints:**
  1. Run `kubectl delete pod -l app=bic-api` and immediately watch `kubectl get pods -w` to see the ReplicaSet spin up a replacement pod.
  2. Intentionally set an invalid `API_DB_HOST` in a test ConfigMap and inspect `kubectl describe pod` + `kubectl logs` to see how failing `readinessProbe` keeps the pod out of Service endpoints while `livenessProbe` (`/health`) stays green.

---

## 60-Second Interview Pitch

> *"I built **Business Copilot**, an end-to-end banking analytics, credit-risk ML, and guarded GenAI platform on a 1.05-million-transaction retail banking dataset. On the data engineering side, I structured a PostgreSQL Medallion pipeline—immutable `raw` Bronze, decoded/validated `staging` Silver, and a `analytics` Star Schema plus `ml` Gold layer—backed by transactional `COPY` ingestion, idempotent watermarking, automated data-quality checks, and least-privilege reader roles. On the cloud and DevOps side, I containerized the FastAPI backend and Streamlit dashboard with non-root multi-stage Docker images and `/health/ready` probes, automated linting, pytest/Selenium testing, and keyless OIDC deployments in GitHub Actions, and codified the AWS architecture—custom VPC with private RDS subnets, S3 Bronze/backup storage, EC2, and CloudWatch alarms—in modular Terraform plus local Kubernetes manifests. That gives the team reproducible infrastructure, zero stored cloud keys, and deterministic, SQL-grounded analytics."*
