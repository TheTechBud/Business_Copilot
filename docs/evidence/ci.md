# GitHub Actions CI Evidence

## Run metadata

| Field | Value |
|---|---|
| Repository | `TheTechBud/Business_Copilot` |
| Workflow | `CI Pipeline` (`.github/workflows/ci.yml`) |
| Commit | [`50340f8f603d816dde7719609e8440c5ec4e94c7`](https://github.com/TheTechBud/Business_Copilot/commit/50340f8f603d816dde7719609e8440c5ec4e94c7) |
| Branch | `main` |
| Trigger | `push` |
| Run number | `#8` |
| Run ID | `50090250439` |
| Started | 2026-12-17 15:35:28 UTC |
| Completed | 2026-12-17 15:37:32 UTC |
| Elapsed wall-clock time | **2 minutes 4 seconds (124 seconds)** |
| Overall conclusion | **SUCCESS** |

Run URL: https://github.com/TheTechBud/Business_Copilot/actions/runs/50090250439

Duration is calculated from GitHub's `run_started_at` timestamp to the completed run's `updated_at` timestamp.

## Job results

All five jobs completed successfully:

| Job | Result |
|---|---|
| Unit Tests & Lint | **SUCCESS** |
| Pipeline Mechanics (PostgreSQL Service) | **SUCCESS** |
| Security & Secret Scan | **SUCCESS** |
| Docker Build & Smoke Test | **SUCCESS** |
| Selenium E2E UI Smoke Test | **SUCCESS** |

## Verification notes

- The run's head SHA exactly matches commit `50340f8f603d816dde7719609e8440c5ec4e94c7`.
- Blocking Ruff lint, offline tests, PostgreSQL-backed pipeline mechanics, security/secret scanning, Docker image build and backend smoke test, and Selenium UI smoke test all completed with successful conclusions.
- This is live GitHub Actions evidence for the push run; it is not a locally estimated duration.
