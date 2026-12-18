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

# 2. Create reader roles with passwords from environment variables
echo ">>> [Entrypoint] Creating and configuring application reader roles..."
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    DO \$\$
    BEGIN
        -- api_reader (used by FastAPI backend)
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${API_DB_USER}') THEN
            CREATE ROLE ${API_DB_USER} WITH LOGIN PASSWORD '${API_DB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
        ELSE
            ALTER ROLE ${API_DB_USER} WITH PASSWORD '${API_DB_PASSWORD}';
        END IF;

        -- copilot_reader (used by Copilot SQL executor)
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${COPILOT_DB_USER}') THEN
            CREATE ROLE ${COPILOT_DB_USER} WITH LOGIN PASSWORD '${COPILOT_DB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
        ELSE
            ALTER ROLE ${COPILOT_DB_USER} WITH PASSWORD '${COPILOT_DB_PASSWORD}';
        END IF;

        -- bi_reader (used by Power BI / direct BI connections)
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${BI_DB_USER}') THEN
            CREATE ROLE ${BI_DB_USER} WITH LOGIN PASSWORD '${BI_DB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
        ELSE
            ALTER ROLE ${BI_DB_USER} WITH PASSWORD '${BI_DB_PASSWORD}';
        END IF;
    END
    \$\$;

    -- Enforce read-only transactions by default on session level
    ALTER ROLE ${API_DB_USER} SET default_transaction_read_only = 'on';
    ALTER ROLE ${API_DB_USER} SET statement_timeout = '10s';
    ALTER ROLE ${API_DB_USER} SET idle_in_transaction_session_timeout = '10s';

    ALTER ROLE ${COPILOT_DB_USER} SET default_transaction_read_only = 'on';
    ALTER ROLE ${COPILOT_DB_USER} SET statement_timeout = '5s';
    ALTER ROLE ${COPILOT_DB_USER} SET idle_in_transaction_session_timeout = '10s';

    ALTER ROLE ${BI_DB_USER} SET default_transaction_read_only = 'on';
    ALTER ROLE ${BI_DB_USER} SET statement_timeout = '10s';
    ALTER ROLE ${BI_DB_USER} SET idle_in_transaction_session_timeout = '10s';

    -- Connect privilege
    GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO ${API_DB_USER}, ${COPILOT_DB_USER}, ${BI_DB_USER};
EOSQL

# 3. Check for seed dump and restore if present
SEED_FILE="/seed/analytics_ml_seed.sql"
SEED_DUMP="/seed/analytics_ml_seed.dump"

if [ -f "$SEED_FILE" ]; then
    echo ">>> [Entrypoint] Restoring seed data from $SEED_FILE..."
    # Strip PostgreSQL 17/18 dump-only directives so dumps taken with newer pg_dump restore cleanly into Postgres 16
    grep -Ev '^(SET transaction_timeout|\\restrict |\\unrestrict )' "$SEED_FILE" \
        | psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB"
elif [ -f "$SEED_DUMP" ]; then
    echo ">>> [Entrypoint] Restoring seed dump from $SEED_DUMP..."
    pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --no-owner --no-privileges "$SEED_DUMP"
else
    echo ">>> [Entrypoint] Notice: No seed file found in /seed/ (analytics_ml_seed.sql or analytics_ml_seed.dump)."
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
