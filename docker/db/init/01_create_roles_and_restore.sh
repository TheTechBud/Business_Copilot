#!/bin/bash
set -e

# ============================================================================
# 01_create_roles_and_restore.sh
# Initializes analytics & ml schemas, creates restricted reader roles,
# restores seed dump if present, and sets up least-privilege permissions.
# ============================================================================

echo ">>> [Entrypoint] Initializing Business Intelligence Copilot database: $POSTGRES_DB..."

# 1. Create schemas analytics and ml
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE SCHEMA IF NOT EXISTS analytics;
    CREATE SCHEMA IF NOT EXISTS ml;
EOSQL

# 2. Create reader roles with passwords from environment variables (safely quoted via psql format())
echo ">>> [Entrypoint] Creating and configuring application reader roles..."
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v api_user="$API_DB_USER" -v api_pw="$API_DB_PASSWORD" \
    -v copilot_user="$COPILOT_DB_USER" -v copilot_pw="$COPILOT_DB_PASSWORD" \
    -v bi_user="$BI_DB_USER" -v bi_pw="$BI_DB_PASSWORD" \
    -v target_db="$POSTGRES_DB" <<-'EOSQL'
    SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'api_user', :'api_pw')
    WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'api_user') \gexec
    SELECT format('ALTER ROLE %I WITH PASSWORD %L', :'api_user', :'api_pw') \gexec

    SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'copilot_user', :'copilot_pw')
    WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'copilot_user') \gexec
    SELECT format('ALTER ROLE %I WITH PASSWORD %L', :'copilot_user', :'copilot_pw') \gexec

    SELECT format('CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'bi_user', :'bi_pw')
    WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'bi_user') \gexec
    SELECT format('ALTER ROLE %I WITH PASSWORD %L', :'bi_user', :'bi_pw') \gexec

    -- Enforce read-only transactions by default on session level
    SELECT format('ALTER ROLE %I SET default_transaction_read_only = ''on''', :'api_user') \gexec
    SELECT format('ALTER ROLE %I SET statement_timeout = ''10s''', :'api_user') \gexec
    SELECT format('ALTER ROLE %I SET idle_in_transaction_session_timeout = ''10s''', :'api_user') \gexec

    SELECT format('ALTER ROLE %I SET default_transaction_read_only = ''on''', :'copilot_user') \gexec
    SELECT format('ALTER ROLE %I SET statement_timeout = ''5s''', :'copilot_user') \gexec
    SELECT format('ALTER ROLE %I SET idle_in_transaction_session_timeout = ''10s''', :'copilot_user') \gexec

    SELECT format('ALTER ROLE %I SET default_transaction_read_only = ''on''', :'bi_user') \gexec
    SELECT format('ALTER ROLE %I SET statement_timeout = ''10s''', :'bi_user') \gexec
    SELECT format('ALTER ROLE %I SET idle_in_transaction_session_timeout = ''10s''', :'bi_user') \gexec

    -- Connect privilege
    SELECT format('GRANT CONNECT ON DATABASE %I TO %I, %I, %I', :'target_db', :'api_user', :'copilot_user', :'bi_user') \gexec
EOSQL

# 3. Check for seed dump and restore if present (prefers full real seed, falls back to synthetic demo seed)
SEED_FILE="/seed/analytics_ml_seed.sql"
SEED_DUMP="/seed/analytics_ml_seed.dump"
DEMO_SEED_FILE="/seed/demo_seed.sql"

if [ -f "$SEED_FILE" ]; then
    echo ">>> [Entrypoint] Restoring seed data from $SEED_FILE..."
    # Strip PostgreSQL 17/18 dump-only directives so dumps taken with newer pg_dump restore cleanly into Postgres 16
    grep -Ev '^(SET transaction_timeout|\\restrict |\\unrestrict )' "$SEED_FILE" \
        | psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
elif [ -f "$SEED_DUMP" ]; then
    echo ">>> [Entrypoint] Restoring seed dump from $SEED_DUMP..."
    pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --no-owner --no-privileges "$SEED_DUMP"
elif [ -f "$DEMO_SEED_FILE" ]; then
    echo ">>> [Entrypoint] Restoring DEMO DATA (synthetic) from $DEMO_SEED_FILE..."
    grep -Ev '^(SET transaction_timeout|\\restrict |\\unrestrict )' "$DEMO_SEED_FILE" \
        | psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
else
    echo ">>> [Entrypoint] Notice: No seed file found in /seed/ (analytics_ml_seed.sql, analytics_ml_seed.dump, or demo_seed.sql)."
    echo ">>> [Entrypoint] Schemas analytics and ml exist; tables can be populated via migrations or seed dump."
fi

# 4. Grant SELECT permissions on analytics and ml tables
echo ">>> [Entrypoint] Granting SELECT privileges on analytics and ml to reader roles..."
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    REVOKE ALL ON SCHEMA public FROM ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
    
    GRANT USAGE ON SCHEMA analytics, ml TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
    GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
    GRANT SELECT ON ALL TABLES IN SCHEMA ml TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};

    ALTER DEFAULT PRIVILEGES IN SCHEMA analytics GRANT SELECT ON TABLES TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
    ALTER DEFAULT PRIVILEGES IN SCHEMA ml GRANT SELECT ON TABLES TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
EOSQL

echo ">>> [Entrypoint] Database initialization finished successfully."
