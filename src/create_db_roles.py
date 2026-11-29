"""
create_db_roles.py - Set up least-privilege database roles (T3.1).

Creates three restricted reader roles:
  1. bi_reader      : Used by Power BI Desktop (reads analytics and ml tables only)
  2. api_reader     : Used by FastAPI backend (reads analytics and ml, 10s statement timeout)
  3. copilot_reader : Used by Copilot SQL executor (reads approved analytics/ml, 5s timeout)

Safety:
  * Prompts for passwords securely via getpass (or reads environment variables).
  * Never hardcodes credentials.
  * Idempotent: safe to run multiple times. Updates passwords and privileges.
  * Grants default_transaction_read_only = ON to reader roles.
  * Reader roles CANNOT read raw or staging schemas, cannot write, and cannot alter tables.

Must be executed by a user with administrative / superuser privileges (e.g. postgres).
"""

from __future__ import annotations

import os
from getpass import getpass
import psycopg
from psycopg import sql

from db_config import DB_SETTINGS, get_password

ROLES = {
    "bi_reader": {
        "statement_timeout": "10s",
        "description": "Power BI Desktop reader role",
    },
    "api_reader": {
        "statement_timeout": "10s",
        "description": "FastAPI backend read-only role",
    },
    "copilot_reader": {
        "statement_timeout": "5s",
        "description": "AI Copilot guarded SQL executor role",
    },
}

ALLOWED_SCHEMAS = ["analytics", "ml"]
FORBIDDEN_SCHEMAS = ["raw", "staging", "public"]


def prompt_password_for_role(role_name: str) -> str:
    env_var = f"{role_name.upper()}_PASSWORD"
    if os.environ.get(env_var):
        return os.environ[env_var]
    while True:
        p1 = getpass(f"Enter new password for role '{role_name}': ")
        if not p1:
            print("Password cannot be empty. Try again.")
            continue
        p2 = getpass(f"Confirm password for role '{role_name}': ")
        if p1 == p2:
            return p1
        print("Passwords do not match. Try again.")


def setup_roles(admin_password: str | None = None) -> None:
    admin_password = admin_password or get_password()

    # Collect passwords for each role before starting transaction
    passwords = {}
    print("\nSetting up passwords for restricted reader roles:")
    for role_name in ROLES:
        passwords[role_name] = prompt_password_for_role(role_name)

    print(f"\nConnecting as {DB_SETTINGS['user']} to configure roles ...", flush=True)
    with psycopg.connect(password=admin_password, **DB_SETTINGS) as conn:
        with conn.cursor() as cur:
            for role_name, config in ROLES.items():
                pwd = passwords[role_name]
                # Check if role exists
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
                exists = cur.fetchone() is not None

                if not exists:
                    print(f"Creating role {role_name} ...")
                    cur.execute(
                        sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(
                            sql.Identifier(role_name),
                            sql.Literal(pwd),
                        )
                    )
                else:
                    print(f"Updating password and attributes for existing role {role_name} ...")
                    cur.execute(
                        sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(
                            sql.Identifier(role_name),
                            sql.Literal(pwd),
                        )
                    )

                # Set session-level safety configurations on the role
                cur.execute(
                    sql.SQL("ALTER ROLE {} SET default_transaction_read_only = 'on'").format(
                        sql.Identifier(role_name)
                    )
                )
                cur.execute(
                    sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
                        sql.Identifier(role_name),
                        sql.Literal(config["statement_timeout"]),
                    )
                )
                cur.execute(
                    sql.SQL("ALTER ROLE {} SET idle_in_transaction_session_timeout = '10s'").format(
                        sql.Identifier(role_name)
                    )
                )

                # Revoke all default privileges on database and public schema
                cur.execute(
                    sql.SQL("REVOKE ALL ON DATABASE {} FROM {}").format(
                        sql.Identifier(DB_SETTINGS["dbname"]), sql.Identifier(role_name)
                    )
                )
                cur.execute(
                    sql.SQL("REVOKE ALL ON SCHEMA public FROM {}").format(
                        sql.Identifier(role_name)
                    )
                )

                # Grant CONNECT on database
                cur.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(DB_SETTINGS["dbname"]), sql.Identifier(role_name)
                    )
                )

                # Revoke access to forbidden schemas explicitly
                for schema in FORBIDDEN_SCHEMAS:
                    cur.execute(
                        sql.SQL("REVOKE ALL ON SCHEMA {} FROM {}").format(
                            sql.Identifier(schema), sql.Identifier(role_name)
                        )
                    )
                    cur.execute(
                        sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}").format(
                            sql.Identifier(schema), sql.Identifier(role_name)
                        )
                    )

                # Grant SELECT access only to analytics and ml
                for schema in ALLOWED_SCHEMAS:
                    cur.execute(
                        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                            sql.Identifier(schema), sql.Identifier(role_name)
                        )
                    )
                    cur.execute(
                        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(
                            sql.Identifier(schema), sql.Identifier(role_name)
                        )
                    )

            conn.commit()
            print("\nSuccessfully created and granted restricted permissions to all reader roles.")

        # Verification check
        print("\nVerifying role permissions across schemas:")
        with conn.cursor() as cur:
            for role_name in ROLES:
                cur.execute("""
                    SELECT table_schema, table_name, privilege_type
                    FROM information_schema.table_privileges
                    WHERE grantee = %s
                    ORDER BY table_schema, table_name
                """, (role_name,))
                privs = cur.fetchall()
                schemas_accessible = {p[0] for p in privs}
                print(f"  Role '{role_name}' has SELECT access on schemas: {sorted(schemas_accessible)}")
                assert not any(s in schemas_accessible for s in ["raw", "staging"]), (
                    f"CRITICAL ERROR: Role '{role_name}' can access forbidden schemas!"
                )
        print("\nVerification PASSED: None of the reader roles can access 'raw' or 'staging'.")


if __name__ == "__main__":
    setup_roles()
