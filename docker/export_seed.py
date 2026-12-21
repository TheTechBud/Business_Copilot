"""
export_seed.py — Export analytics & ml schemas from local PostgreSQL for Docker seeding.

Usage:
    python docker/export_seed.py

This dumps schemas 'analytics' and 'ml' into:
    docker/db/seed/analytics_ml_seed.sql
The dump is excluded by .gitignore and can be mounted into the Docker PostgreSQL container.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# Add project root to path for db_config
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from src.db_config import DB_SETTINGS, get_password
except ImportError:
    # Fallbacks if running standalone
    DB_SETTINGS = {
        "host": "localhost",
        "port": 5432,
        "dbname": "business_analytics_copilot",
        "user": "postgres",
    }
    def get_password():
        from getpass import getpass
        return os.environ.get("PGPASSWORD") or getpass(f"PostgreSQL password for user {DB_SETTINGS['user']}: ")


def find_pg_dump() -> str:
    """Finds pg_dump executable on PATH or standard PostgreSQL installation paths."""
    on_path = shutil.which("pg_dump")
    if on_path:
        return on_path

    # Common Windows installation directories
    candidate_dirs = [
        Path(r"C:\Program Files\PostgreSQL\18\bin"),
        Path(r"C:\Program Files\PostgreSQL\17\bin"),
        Path(r"C:\Program Files\PostgreSQL\16\bin"),
        Path(r"C:\Program Files\PostgreSQL\15\bin"),
        Path(r"C:\Program Files\PostgreSQL\14\bin"),
    ]
    for d in candidate_dirs:
        exe = d / "pg_dump.exe"
        if exe.exists():
            return str(exe)

    raise FileNotFoundError(
        "pg_dump executable not found on PATH or in standard PostgreSQL directories. "
        "Please add PostgreSQL bin directory to your PATH."
    )


def export_seed() -> None:
    seed_dir = ROOT_DIR / "docker" / "db" / "seed"
    seed_dir.mkdir(parents=True, exist_ok=True)
    out_file = seed_dir / "analytics_ml_seed.sql"

    pg_dump_bin = find_pg_dump()
    print(f"Using pg_dump: {pg_dump_bin}")

    env = os.environ.copy()
    pwd = get_password()
    if pwd:
        env["PGPASSWORD"] = pwd

    cmd = [
        pg_dump_bin,
        "-h", str(DB_SETTINGS.get("host", "localhost")),
        "-p", str(DB_SETTINGS.get("port", 5432)),
        "-U", str(DB_SETTINGS.get("user", "postgres")),
        "-d", str(DB_SETTINGS.get("dbname", "business_analytics_copilot")),
        "--schema=analytics",
        "--schema=ml",
        "--no-owner",
        "--no-privileges",
        "--clean",
        "--if-exists",
        f"--file={out_file}",
    ]

    print(f"Exporting analytics and ml schemas to {out_file} ...")
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"Error executing pg_dump:\n{result.stderr}", file=sys.stderr)
        sys.exit(result.returncode)

    # Strip PostgreSQL 17/18-only directives so the seed file restores cleanly on postgres:16-alpine
    tmp_file = out_file.with_suffix(".sql.tmp")
    with open(out_file, "r", encoding="utf-8") as src, open(tmp_file, "w", encoding="utf-8", newline="\n") as dst:
        for line in src:
            if line.startswith(("SET transaction_timeout", "\\restrict ", "\\unrestrict ")):
                continue
            dst.write(line)
    tmp_file.replace(out_file)

    size_mb = out_file.stat().st_size / (1024 * 1024)
    print(f"Seed export successful: {out_file} ({size_mb:.2f} MB)")
    print("This file will be automatically restored by docker-compose when the database container starts.")


if __name__ == "__main__":
    export_seed()
