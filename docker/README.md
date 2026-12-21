# Docker Containerization & Deployment Guide

This directory contains the production-grade Docker configuration for the **Business Intelligence Copilot** platform.

---

## 1. Architecture Overview

The multi-container stack consists of three isolated services orchestrated via `docker-compose.yml`:

```
┌─────────────────────────────────────────────────────────────┐
│                       Host Machine                          │
│                                                             │
│   Ollama LLM (Optional, on host port 11434)                 │
│         ▲                                                   │
│         │ (host.docker.internal:11434)                      │
│         │                                                   │
│   ┌─────┴───────────────┐     HTTP     ┌────────────────┐   │
│   │   bic-api           │◄─────────────┤  bic-frontend  │   │
│   │   (FastAPI:8000)    │              │ (Streamlit:8501│   │
│   │   Non-root appuser  │              │ Non-root app   │   │
│   └─────┬───────────────┘              └────────────────┘   │
│         │ (Internal network: bic_network)                   │
│         ▼                                                   │
│   ┌─────────────────────┐                                   │
│   │   bic-postgres      │                                   │
│   │   (Postgres 16)     │                                   │
│   │   analytics + ml    │                                   │
│   └─────────────────────┘                                   │
└─────────────────────────────────────────────────────────────┘
```

| Service | Base Image | Role | Security / Port |
|---------|------------|------|-----------------|
| **`db`** | `postgres:16-alpine` | Houses `analytics` star schema and `ml` prediction tables | Port `127.0.0.1:5432`, restricted reader roles |
| **`api`** | `python:3.12-slim` (Multi-stage) | FastAPI REST backend & GenAI Copilot query engine | Port `127.0.0.1:8000`, runs as non-root `appuser` (UID 1000) |
| **`frontend`** | `python:3.12-slim` | Streamlit interactive BI dashboard | Port `127.0.0.1:8501`, runs as non-root `appuser` (UID 1000) |
| **`ollama`** | Host process | Local LLM inference (Mistral / Qwen) | Runs on host; reachable via `host.docker.internal` |

---

## 2. Security & Design Principles

1. **Least-Privilege Non-Root Execution:**  
   Both application containers (`bic-api` and `bic-frontend`) define an isolated user `appuser` (UID 1000) and drop root privileges before launching services.
2. **Multi-Stage Build for Backend:**  
   `docker/backend.Dockerfile` compiles C extensions (`psycopg`, build tools) in a temporary builder stage. The final runtime container copies only pre-built wheels and `libpq5`, minimizing image attack surface and size.
3. **Restricted Reader Roles:**  
   The application never connects as `postgres`. The backend uses `api_reader` and Copilot uses `copilot_reader`. Both have:
   - `SELECT`-only privileges on `analytics` and `ml` schemas.
   - Zero access to `raw`, `staging`, or `public`.
   - `default_transaction_read_only = 'on'`.
   - 10-second (API) and 5-second (Copilot) statement timeouts.
4. **No Baked Secrets:**  
   Zero credentials or `.env` files exist in any image layer. Credentials pass strictly through environment variables.
5. **Local Loopback Binding:**  
   Ports publish to `127.0.0.1` only, preventing exposure across external local networks.

---

## 3. Seed Dump & Database Sizing

Because the underlying Berka dataset has unverified redistributable terms, raw data and database dumps are **not committed to Git**.

Instead, seed data is generated locally by dumping only the transformed `analytics` and `ml` schemas.

### Measured Database Sizes (from PostgreSQL instance):
- `analytics.fact_transactions`: **148 MB** (1,056,320 rows)
- `ml.account_segments`: **560 kB** (4,500 accounts)
- `analytics.dim_account`: **536 kB** (4,500 accounts)
- `ml.loan_risk_scores`: **448 kB** (682 loans)
- `analytics.dim_date`: **336 kB** (2,191 days)
- `analytics.fact_loans`: **152 kB** (682 loans)
- `analytics.dim_district`: **40 kB** (77 districts)
- `analytics.dim_txn_category`: **32 kB** (8 categories)
- **Total Database Footprint:** **149.90 MB (0.1464 GB)**  
  *(Comfortably within Neon's 1 GB free serverless tier).*

### Generated Seed Dump:
- `docker/db/seed/analytics_ml_seed.sql`: **76.48 MB** (uncompressed SQL text).

---

## 4. Quickstart: Running with Docker Compose

### Prerequisites
- Docker Engine & Docker Compose (or Docker Desktop on Windows/Mac)
- Local PostgreSQL instance with populated `analytics` and `ml` schemas

### Step 1: Export Seed Dump from Local Database
Run the automated seed exporter:
```bash
python docker/export_seed.py
```
This generates `docker/db/seed/analytics_ml_seed.sql`.

### Step 2: Configure Environment
Copy the example environment configuration:
```bash
cp .env.example .env
```
Ensure `PGPASSWORD=<your-password>` (your chosen container database password).

### Step 3: Build & Start Containers
```bash
docker compose up --build
```

The services will initialize in dependency order:
1. `db` starts, runs `01_create_roles_and_restore.sh`, loads `analytics_ml_seed.sql`, and signals healthy.
2. `api` starts as `appuser`, verifies database connectivity, and signals healthy.
3. `frontend` starts as `appuser` and connects to `http://api:8000`.

### Step 4: Access the Applications
- **Streamlit Frontend:** [http://localhost:8501](http://localhost:8501)
- **FastAPI OpenAPI Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **API Health Endpoint:** [http://localhost:8000/health](http://localhost:8000/health)
- **API Readiness Endpoint:** [http://localhost:8000/health/ready](http://localhost:8000/health/ready)

### Step 5: Clean Teardown
To stop all containers and remove persistent named volumes:
```bash
docker compose down -v
```

---

## 5. Why Ollama Remains on the Host

Ollama is not containerized in `docker-compose.yml` for several practical reasons:
1. **GPU Acceleration:** Passthrough of NVIDIA CUDA GPUs to Docker containers on Windows requires the WSL2 CUDA driver toolkit and custom Docker runtime flags, adding fragility.
2. **Model Footprint:** LLM weights (1.5 GB to 5 GB) balloon container images and slow cold starts.
3. **Graceful Fallback:** The Copilot backend is architected to check Ollama availability. If Ollama is offline or uninstalled, the system automatically falls back to verified deterministic template answers.
