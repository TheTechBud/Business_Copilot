-- 09_create_ml_schema.sql
-- Model outputs live in their OWN schema "ml", on purpose: build_warehouse.py --rebuild drops "staging" and
-- "analytics" with CASCADE, and trained-model results must survive that. Safe to re-run (IF NOT EXISTS).
-- No foreign key to analytics.fact_loans for the same reason: a CASCADE drop would silently remove it.

CREATE SCHEMA IF NOT EXISTS ml;

CREATE TABLE IF NOT EXISTS ml.loan_risk_scores (
    loan_id      INTEGER       PRIMARY KEY,
    risk_score   NUMERIC(6,4)  NOT NULL,   -- out-of-fold score, higher = riskier. A SCORE, not a calibrated probability.
    risk_rank    INTEGER       NOT NULL,   -- 1 = riskiest of all loans
    risk_band    TEXT          NOT NULL,   -- high = riskiest 20%, medium = next 30%, low = the rest
    top_factors  JSONB         NOT NULL,   -- up to 3 features pushing this loan's score up (what-if, not causal)
    model_name   TEXT          NOT NULL,
    scored_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);
