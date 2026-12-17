-- 00_create_etl_audit.sql
-- Phase 2 (Data Engineering Rigor): Pipeline execution audit & high-watermark tracking.
-- Safe to run repeatedly (idempotent IF NOT EXISTS).

CREATE SCHEMA IF NOT EXISTS etl_audit;

CREATE TABLE IF NOT EXISTS etl_audit.pipeline_runs (
    run_id           BIGSERIAL PRIMARY KEY,
    pipeline_name    TEXT        NOT NULL,
    mode             TEXT        NOT NULL,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    status           TEXT        NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),
    watermark_before INTEGER,
    watermark_after  INTEGER,
    rows_extracted   INTEGER     NOT NULL DEFAULT 0,
    rows_loaded      INTEGER     NOT NULL DEFAULT 0,
    error_message    TEXT
);

CREATE TABLE IF NOT EXISTS etl_audit.watermarks (
    pipeline_name  TEXT PRIMARY KEY,
    last_watermark INTEGER     NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
