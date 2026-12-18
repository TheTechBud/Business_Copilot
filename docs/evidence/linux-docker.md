# Docker Compose Live Verification Evidence

## Environment & Date
- **Date:** 2026-12-18
- **Docker Engine:** `29.10.2` (Docker Desktop on Windows)
- **Docker Compose:** `v5.8.1`
- **Host Note:** Local PostgreSQL 18 occupies TCP `:5432`, so Compose verified with `DB_HOST_PORT=5433` (`127.0.0.1:5433->5432/tcp`).

## Runtime Bugs Caught & Fixed During Verification
1. **`ALLOWED_ORIGINS` parsing (`backend/app/config.py`):** `pydantic-settings` attempted JSON decoding of comma-separated `ALLOWED_ORIGINS` before the validator ran; fixed with `Annotated[List[str], NoDecode]` and unit-tested in `tests/test_api_unit.py`.
2. **PostgreSQL 18 seed dump compatibility (`docker/db/init/01_create_roles_and_restore.sh`, `docker/export_seed.py`):** Stripped PG 17/18-only `SET transaction_timeout`, `\restrict`, and `\unrestrict` lines so dumps created by PG 18 restore cleanly into `postgres:16-alpine`.
3. **TCP readiness race (`docker-compose.yml`):** Updated `db` healthcheck to `pg_isready -h 127.0.0.1` so `api` waits until seed restoration finishes and PostgreSQL listens on TCP `:5432`.

## Verified Live Run Output
```text
Container bic-postgres Healthy
Container bic-api      Healthy
Container bic-frontend Healthy

GET http://127.0.0.1:8000/health         -> HTTP 200 {"status":"ok","version":"1.0.0",...}
GET http://127.0.0.1:8000/health/ready   -> HTTP 200 {"status":"ok","database":"ok","llm_reachable":false,...}
GET http://127.0.0.1:8000/analytics/summary -> HTTP 200 {"accounts_open":4500,"customer_transactions":715797,"loans":682,"loans_in_trouble":76,...}
GET http://127.0.0.1:8501/healthz        -> HTTP 200
```
