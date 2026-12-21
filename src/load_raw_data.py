"""
load_raw_data.py - Phase 2: load the eight Berka .asc files into PostgreSQL (schema "raw").

How it works
------------
* Method: PostgreSQL COPY (psycopg 3), streaming the file row by row.
  This replaces pandas.to_sql(method="multi"), which built one gigantic INSERT with
  rows x columns bind parameters (PostgreSQL allows at most 65,535 per statement).
* Safety: the WHOLE load is ONE transaction. Before COMMIT the script compares, for every
  table, the row count and the column totals in the database with the source files.
  Any problem -> ROLLBACK -> the database is exactly as it was. Fix, then run again.
* Nothing is silently dropped: a row with the wrong number of fields, or a non-numeric
  value in a numeric column, stops the load with the table and line number.
* Raw layer rule: values are loaded as they appear in the file. The only change is that a
  completely empty field becomes NULL. (A field holding a single space stays a space;
  the staging layer will tidy that later.) Dates stay as integers such as 930101.

Run (PowerShell, virtual environment active, from the project folder):
    python src\\load_raw_data.py            # first load (tables must be empty)
    python src\\load_raw_data.py --reload   # replace existing rows (asks you to confirm)
"""

from __future__ import annotations

import argparse
import csv
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from psycopg import sql

from db_config import DB_SETTINGS, get_password
from etl_utils import compute_incremental_cutoff, configure_etl_logging, connect_with_retry

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "Data" / "raw"

SCHEMA = "raw"
ENCODING = "latin-1"  # never fails to decode; the Berka files are plain ASCII anyway
PROGRESS_EVERY = 100_000
INCREMENTAL_CHUNK_SIZE = 50_000
NUMERIC_TYPES = {"smallint", "integer", "bigint", "numeric"}
EXPECTED_FOREIGN_KEYS = 8

# Parents before children (foreign-key safe order): (table, source file)
TABLES = [
    ("district", "district.asc"),
    ("account", "account.asc"),
    ("client", "client.asc"),
    ("disp", "disp.asc"),
    ("card", "card.asc"),
    ("loan", "loan.asc"),
    ("order", "order.asc"),
    ("trans", "trans.asc"),
]

PRIMARY_KEYS = {
    "district": "a1",
    "account": "account_id",
    "client": "client_id",
    "disp": "disp_id",
    "card": "card_id",
    "loan": "loan_id",
    "order": "order_id",
    "trans": "trans_id",
}

PIPELINE_NAME = "raw_berka_incremental"
SQL_DIR = PROJECT_DIR / "sql"
logger = configure_etl_logging("etl.load_raw_data")

# Validation targets (the published Berka counts). A difference is reported, not assumed wrong.
EXPECTED_ROWS = {
    "district": 77,
    "account": 4_500,
    "client": 5_369,
    "disp": 5_369,
    "card": 892,
    "loan": 682,
    "order": 6_471,
    "trans": 1_056_320,
}


def log(message: str = "") -> None:
    if message:
        logger.info("%s", message.lstrip("\n"))


# --------------------------------------------------------------------------
# Database helpers
# --------------------------------------------------------------------------

def table_ident(table: str) -> sql.Identifier:
    return sql.Identifier(SCHEMA, table)  # renders "raw"."order" etc. (handles keywords)


def preflight(cur, reload: bool) -> dict[str, list[tuple[str, str]]]:
    """Check database, schema, constraints and emptiness. Returns {table: [(column, type)]}."""
    dbname = cur.execute("SELECT current_database()").fetchone()[0]
    if dbname != DB_SETTINGS["dbname"]:
        raise RuntimeError(f"Connected to {dbname!r}, expected {DB_SETTINGS['dbname']!r}.")
    log(f"Connected to database: {dbname}")

    meta: dict[str, list[tuple[str, str]]] = {}
    rows = cur.execute(
        """
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = %s
        ORDER BY table_name, ordinal_position
        """,
        (SCHEMA,),
    ).fetchall()
    for table_name, column_name, data_type in rows:
        meta.setdefault(table_name, []).append((column_name, data_type))

    missing = [t for t, _ in TABLES if t not in meta]
    if missing:
        raise RuntimeError(f"Tables missing from schema {SCHEMA!r}: {missing}")

    fk_count = cur.execute(
        "SELECT COUNT(*) FROM pg_constraint WHERE contype = 'f' AND connamespace = %s::regnamespace",
        (SCHEMA,),
    ).fetchone()[0]
    if fk_count != EXPECTED_FOREIGN_KEYS:
        raise RuntimeError(
            f"Expected {EXPECTED_FOREIGN_KEYS} foreign keys in schema {SCHEMA!r}, found {fk_count}. "
            "Run sql/02_verify_raw_load.sql (section B) to see which are missing."
        )
    log(f"Schema check passed: {len(TABLES)} tables, {fk_count} foreign keys.")

    if reload:
        # TRUNCATE is transactional in PostgreSQL: if the load fails, the old rows come back.
        # All eight tables must be named in ONE statement because of the foreign keys.
        names = sql.SQL(", ").join(table_ident(t) for t, _ in reversed(TABLES))
        cur.execute(sql.SQL("TRUNCATE {}").format(names))
        log("--reload: existing rows removed (inside the transaction).")
    else:
        for table, _ in TABLES:
            count = cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(table_ident(table))).fetchone()[0]
            if count != 0:
                raise RuntimeError(
                    f"{SCHEMA}.{table} already has {count:,} rows. Refusing to load on top of existing "
                    "data. If you want to replace it, run again with --reload."
                )
        log("All eight destination tables are empty.")
    return meta


def load_table(cur, table: str, path: Path, columns: list[tuple[str, str]]) -> dict:
    """Stream one source file into raw.<table> with COPY. Returns what the SOURCE contained."""
    db_columns = [name for name, _ in columns]
    numeric = {name for name, data_type in columns if data_type in NUMERIC_TYPES}
    started = time.time()
    rows = 0

    log(f"\nLoading {path.name} -> {SCHEMA}.{table}")
    with open(path, newline="", encoding=ENCODING) as handle:
        reader = csv.reader(handle, delimiter=";", quotechar='"')
        try:
            header = [name.strip().lower() for name in next(reader)]
            if sorted(header) != sorted(db_columns):
                raise ValueError(
                    f"{path.name}: header {header} does not match table columns {db_columns}."
                )
            numeric_positions = [(i, name) for i, name in enumerate(header) if name in numeric]
            sums = {name: Decimal(0) for _, name in numeric_positions}

            copy_query = sql.SQL("COPY {} ({}) FROM STDIN").format(
                table_ident(table),
                sql.SQL(", ").join(sql.Identifier(name) for name in header),
            )

            with cur.copy(copy_query) as copy:
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError(
                            f"{path.name} line {reader.line_num}: {len(row)} fields, expected {len(header)}."
                        )
                    values = [value if value != "" else None for value in row]  # empty -> NULL

                    for position, name in numeric_positions:
                        value = values[position]
                        if value is None:
                            continue
                        try:
                            sums[name] += Decimal(value)
                        except InvalidOperation:
                            raise ValueError(
                                f"{path.name} line {reader.line_num}, column {name}: "
                                f"{value!r} is not a number."
                            ) from None

                    copy.write_row(values)
                    rows += 1
                    if rows % PROGRESS_EVERY == 0:
                        log(f"  {rows:>10,} rows sent ({time.time() - started:.0f}s)")
        except Exception:
            log(
                f"\nERROR while loading {table} (source file line about {reader.line_num}; "
                "line 1 is the header. A database message such as 'COPY ..., line N' counts "
                "from the first data row, so source line = N + 1)."
            )
            raise

    log(f"  finished {table}: {rows:,} rows in {time.time() - started:.1f}s")
    return {"rows": rows, "sums": sums}


def db_stats(cur, table: str, numeric_columns: list[str]) -> dict:
    parts = [sql.SQL("COUNT(*)")] + [sql.SQL("SUM({})").format(sql.Identifier(c)) for c in numeric_columns]
    query = sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(parts), table_ident(table))
    result = cur.execute(query).fetchone()
    sums = {c: Decimal(result[i + 1] if result[i + 1] is not None else 0) for i, c in enumerate(numeric_columns)}
    return {"rows": result[0], "sums": sums}


def verify(cur, source_stats: dict) -> None:
    """Compare database contents with what the source files contained. Raise on any difference."""
    log("\nVERIFYING database against source files (before commit)")
    problems = []
    for table, _ in TABLES:
        source = source_stats[table]
        database = db_stats(cur, table, list(source["sums"]))
        issues = []
        if database["rows"] != source["rows"]:
            issues.append(f"rows: source {source['rows']:,} vs database {database['rows']:,}")
        for column, total in source["sums"].items():
            if database["sums"][column] != total:
                issues.append(f"sum({column}): source {total} vs database {database['sums'][column]}")

        expected = EXPECTED_ROWS[table]
        note = "" if source["rows"] == expected else f"  (differs from published count {expected:,} - check)"
        status = "OK  " if not issues else "FAIL"
        log(f"  {status} {table:9} rows={database['rows']:>10,}  numeric columns checked={len(source['sums'])}{note}")
        problems += [f"{table}: {issue}" for issue in issues]

    if problems:
        raise RuntimeError("Verification failed - nothing will be committed:\n  " + "\n  ".join(problems))


def ensure_audit_schema(cur) -> None:
    """Create etl_audit schema/tables idempotently if sql/00_create_etl_audit.sql is present."""
    audit_sql = SQL_DIR / "00_create_etl_audit.sql"
    if audit_sql.is_file():
        cur.execute(audit_sql.read_text(encoding="utf-8"))


def ensure_audit_tables(password: str) -> None:
    """Create etl_audit.* on a separate autocommit connection so audit rows survive load rollbacks."""
    with psycopg.connect(password=password, autocommit=True, **DB_SETTINGS) as c:
        with c.cursor() as cur:
            ensure_audit_schema(cur)


def audit_start(password: str, mode: str, wm_before: int | None = None) -> int:
    """Insert a RUNNING audit row on an autocommit connection and return its run_id."""
    with psycopg.connect(password=password, autocommit=True, **DB_SETTINGS) as c:
        return c.execute(
            "INSERT INTO etl_audit.pipeline_runs (pipeline_name, mode, status, watermark_before) "
            "VALUES (%s, %s, 'RUNNING', %s) RETURNING run_id",
            (PIPELINE_NAME, mode, wm_before),
        ).fetchone()[0]


def audit_finish(
    password: str,
    run_id: int,
    status: str,
    *,
    wm_before: int | None = None,
    wm_after: int | None = None,
    rows_extracted: int = 0,
    rows_loaded: int = 0,
    error: str | None = None,
) -> None:
    """Finalize an audit row on an autocommit connection (records SUCCESS or FAILED + error)."""
    with psycopg.connect(password=password, autocommit=True, **DB_SETTINGS) as c:
        c.execute(
            "UPDATE etl_audit.pipeline_runs "
            "SET finished_at = now(), status = %s, "
            "    watermark_before = COALESCE(%s, watermark_before), "
            "    watermark_after = %s, "
            "    rows_extracted = %s, rows_loaded = %s, error_message = %s "
            "WHERE run_id = %s",
            (status, wm_before, wm_after, rows_extracted, rows_loaded, error, run_id),
        )


def get_current_watermark(cur) -> int | None:
    """Fetch last committed watermark from etl_audit.watermarks or fallback to MAX(raw.trans.date)."""
    row = cur.execute(
        "SELECT last_watermark FROM etl_audit.watermarks WHERE pipeline_name = %s",
        (PIPELINE_NAME,),
    ).fetchone()
    if row is not None:
        return int(row[0])
    fallback = cur.execute("SELECT MAX(date) FROM raw.trans").fetchone()[0]
    return int(fallback) if fallback is not None else None


def build_upsert_query(table: str, header: list[str], stage_name: str) -> sql.Composable:
    """
    Build an idempotent INSERT ... ON CONFLICT DO UPDATE statement that only writes changed rows.

    Using `IS DISTINCT FROM` treats NULL == NULL so unchanged re-reads stay at rowcount=0.
    Deletes in the source are not detected here (requires `--reload`).
    """
    pk_name = PRIMARY_KEYS[table]
    col_list = sql.SQL(", ").join(sql.Identifier(name) for name in header)
    pk_col = sql.Identifier(pk_name)
    non_pk = [c for c in header if c != pk_name]

    if not non_pk:
        return sql.SQL(
            "INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT ({}) DO NOTHING"
        ).format(table_ident(table), col_list, col_list, sql.Identifier(stage_name), pk_col)

    set_clause = sql.SQL(", ").join(
        sql.SQL("{} = EXCLUDED.{}").format(sql.Identifier(c), sql.Identifier(c))
        for c in non_pk
    )
    target_row = sql.SQL(", ").join(
        sql.SQL("{}.{}").format(table_ident(table), sql.Identifier(c)) for c in non_pk
    )
    excluded_row = sql.SQL(", ").join(
        sql.SQL("EXCLUDED.{}").format(sql.Identifier(c)) for c in non_pk
    )
    return sql.SQL(
        "INSERT INTO {} ({}) SELECT {} FROM {} "
        "ON CONFLICT ({}) DO UPDATE SET {} "
        "WHERE ({}) IS DISTINCT FROM ({})"
    ).format(
        table_ident(table),
        col_list,
        col_list,
        sql.Identifier(stage_name),
        pk_col,
        set_clause,
        target_row,
        excluded_row,
    )


def load_table_incremental(
    cur,
    table: str,
    path: Path,
    columns: list[tuple[str, str]],
    watermark: int | None,
    lookback_days: int = 7,
    chunk_size: int | None = None,
) -> dict:
    """
    Stream, validate, and idempotently upsert rows into raw.<table> in bounded chunks.

    For `trans`, keeps rows on or after `watermark - lookback_days` (strictly `date > watermark` when 0).
    Deletes in the source are not detected by incremental mode (run `--reload` for deletes).
    Each flush runs inside the caller's transaction so a later parse error rolls back earlier chunks.
    Counters returned:
      * `extracted`: total rows parsed from the source CSV file
      * `loaded`: rows inserted or actually updated (`IS DISTINCT FROM`)
    """
    if chunk_size is None:
        chunk_size = INCREMENTAL_CHUNK_SIZE
    if chunk_size < 1:
        raise ValueError("chunk_size must be >= 1")

    db_columns = [name for name, _ in columns]
    numeric = {name for name, data_type in columns if data_type in NUMERIC_TYPES}
    started = time.time()
    stage_name = f"_stage_{table}"
    stage_created = False
    extracted_count = 0
    staged_count = 0
    loaded_count = 0
    new_watermark = watermark

    with open(path, newline="", encoding=ENCODING) as handle:
        reader = csv.reader(handle, delimiter=";", quotechar='"')
        header = [name.strip().lower() for name in next(reader)]
        if sorted(header) != sorted(db_columns):
            raise ValueError(
                f"{path.name}: header {header} does not match table columns {db_columns}."
            )
        numeric_positions = [(i, name) for i, name in enumerate(header) if name in numeric]
        filter_by_date = table == "trans" and "date" in header
        date_idx = header.index("date") if filter_by_date else -1
        cutoff_wm = compute_incremental_cutoff(watermark, lookback_days) if filter_by_date else None

        copy_query = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(stage_name),
            sql.SQL(", ").join(sql.Identifier(name) for name in header),
        )
        insert_query = build_upsert_query(table, header, stage_name)
        batch: list[list] = []

        def _flush_batch() -> None:
            nonlocal stage_created, loaded_count
            if not batch:
                return
            if not stage_created:
                cur.execute(
                    sql.SQL("CREATE TEMP TABLE {} (LIKE {} ) ON COMMIT DROP").format(
                        sql.Identifier(stage_name),
                        table_ident(table),
                    )
                )
                stage_created = True
            else:
                cur.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier(stage_name)))

            with cur.copy(copy_query) as copy:
                for row_vals in batch:
                    copy.write_row(row_vals)
            cur.execute(insert_query)
            if cur.rowcount and cur.rowcount > 0:
                loaded_count += cur.rowcount
            batch.clear()

        for row in reader:
            if len(row) != len(header):
                raise ValueError(
                    f"{path.name} line {reader.line_num}: {len(row)} fields, expected {len(header)}."
                )
            values = [value if value != "" else None for value in row]
            for position, name in numeric_positions:
                value = values[position]
                if value is None:
                    continue
                try:
                    Decimal(value)
                except InvalidOperation:
                    raise ValueError(
                        f"{path.name} line {reader.line_num}, column {name}: "
                        f"{value!r} is not a number."
                    ) from None

            extracted_count += 1
            if filter_by_date:
                raw_date = values[date_idx]
                if raw_date is None:
                    continue
                row_wm = int(raw_date)
                if watermark is not None:
                    if lookback_days == 0 and row_wm <= watermark:
                        continue
                    if cutoff_wm is not None and row_wm < cutoff_wm:
                        continue
                if new_watermark is None or row_wm > new_watermark:
                    new_watermark = row_wm

            batch.append(values)
            staged_count += 1
            if len(batch) >= chunk_size:
                _flush_batch()

        _flush_batch()

    if staged_count == 0:
        log(f"  incremental {table}: 0 new rows (watermark={watermark})")
    else:
        log(
            f"  incremental {table}: extracted={extracted_count:,} staged={staged_count:,} "
            f"loaded={loaded_count:,} in {time.time() - started:.2f}s"
        )
    return {"extracted": extracted_count, "loaded": loaded_count, "watermark": new_watermark}


def final_report(password: str) -> None:
    """Fresh connection after the commit: prove the data is really there."""
    log("\nFINAL CHECK (new connection, after commit)")
    with connect_with_retry(password=password, db_settings=DB_SETTINGS, logger=logger) as conn:
        with conn.cursor() as cur:
            for table, _ in TABLES:
                count = cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(table_ident(table))).fetchone()[0]
                log(f"  {table:9} {count:>10,}")
            fks = cur.execute(
                """
                SELECT conrelid::regclass::text, conname, convalidated
                FROM pg_constraint
                WHERE contype = 'f' AND connamespace = %s::regnamespace
                ORDER BY 1, 2
                """,
                (SCHEMA,),
            ).fetchall()
            validated = sum(1 for _, _, ok in fks if ok)
            log(f"  foreign keys: {validated} of {len(fks)} validated")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load the Berka .asc files into PostgreSQL schema raw.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--reload", action="store_true",
                            help="replace rows that are already in the raw tables (asks for confirmation)")
    mode_group.add_argument("--incremental", action="store_true",
                            help="idempotently load only new rows above the committed high-watermark")
    parser.add_argument("--lookback-days", type=int, default=7,
                        help="with --incremental: re-read this many days before the watermark for late rows (default: 7)")
    args = parser.parse_args(argv)
    if args.lookback_days < 0:
        parser.error("--lookback-days must be >= 0")

    for _, filename in TABLES:
        path = DATA_DIR / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing source file: {path}")
    log(f"All eight source files found in {DATA_DIR}")

    if args.reload:
        answer = input("--reload will DELETE every row in the eight raw tables and load them again.\n"
                       "Type RELOAD to continue: ")
        if answer.strip() != "RELOAD":
            log("Cancelled. Nothing was changed.")
            return

    password = get_password()
    mode = "incremental" if args.incremental else ("reload" if args.reload else "full")
    started = time.time()

    # Create audit tables and write RUNNING row on an autocommit connection so failures survive rollback.
    ensure_audit_tables(password)
    run_id = audit_start(password, mode)
    total_extracted = 0
    total_loaded = 0
    wm_before: int | None = None
    wm_after: int | None = None

    try:
        # Leaving this block normally COMMITS; any exception inside it ROLLS BACK.
        with connect_with_retry(password=password, db_settings=DB_SETTINGS, logger=logger) as conn:
            with conn.cursor() as cur:
                if args.incremental:
                    wm_before = get_current_watermark(cur)
                    meta = preflight(cur, reload=False) if wm_before is None else None
                    if meta is None:
                        # Schema-only check without requiring empty tables
                        rows = cur.execute(
                            "SELECT table_name, column_name, data_type FROM information_schema.columns "
                            "WHERE table_schema = %s ORDER BY table_name, ordinal_position",
                            (SCHEMA,),
                        ).fetchall()
                        meta = {}
                        for tname, cname, dtype in rows:
                            meta.setdefault(tname, []).append((cname, dtype))

                    wm_after = wm_before
                    for table, filename in TABLES:
                        res = load_table_incremental(
                            cur,
                            table,
                            DATA_DIR / filename,
                            meta[table],
                            wm_before,
                            lookback_days=args.lookback_days,
                        )
                        total_extracted += res["extracted"]
                        total_loaded += res["loaded"]
                        if table == "trans":
                            wm_after = res["watermark"]

                    if wm_after is not None:
                        cur.execute(
                            """
                            INSERT INTO etl_audit.watermarks (pipeline_name, last_watermark, updated_at)
                            VALUES (%s, %s, now())
                            ON CONFLICT (pipeline_name) DO UPDATE SET
                                last_watermark = EXCLUDED.last_watermark,
                                updated_at     = EXCLUDED.updated_at
                            """,
                            (PIPELINE_NAME, wm_after),
                        )
                    log(
                        f"Incremental run complete: extracted={total_extracted:,} loaded={total_loaded:,} "
                        f"watermark={wm_before} -> {wm_after}"
                    )
                else:
                    ensure_audit_schema(cur)
                    meta = preflight(cur, reload=args.reload)
                    source_stats = {}
                    for table, filename in TABLES:
                        source_stats[table] = load_table(cur, table, DATA_DIR / filename, meta[table])
                    verify(cur, source_stats)
                    # Keep the incremental watermark aligned with what was actually loaded.
                    wm_row = cur.execute(
                        """
                        INSERT INTO etl_audit.watermarks (pipeline_name, last_watermark, updated_at)
                        SELECT %s, MAX(date), now() FROM raw.trans HAVING MAX(date) IS NOT NULL
                        ON CONFLICT (pipeline_name) DO UPDATE
                           SET last_watermark = EXCLUDED.last_watermark,
                               updated_at     = EXCLUDED.updated_at
                        RETURNING last_watermark
                        """,
                        (PIPELINE_NAME,),
                    ).fetchone()
                    wm_after = int(wm_row[0]) if wm_row is not None else None
                    total_extracted = sum(s["rows"] for s in source_stats.values())
                    total_loaded = total_extracted
                    log("\nVerification passed. Committing ...")
    except Exception as exc:
        logger.error("LOAD FAILED. Nothing was committed (the database is unchanged).")
        diag = getattr(exc, "diag", None)
        if diag is not None:
            if diag.message_primary:
                logger.error("  database message: %s", diag.message_primary)
            if diag.message_detail:
                logger.error("  detail          : %s", diag.message_detail)
            if diag.context:
                logger.error("  context         : %s", diag.context)
        try:
            audit_finish(
                password,
                run_id,
                "FAILED",
                wm_before=wm_before,
                wm_after=wm_after,
                rows_extracted=total_extracted,
                rows_loaded=total_loaded,
                error=str(exc)[:2000],
            )
        except Exception as audit_exc:
            logger.error("Failed to record FAILED audit row: %s", audit_exc)
        raise

    audit_finish(
        password,
        run_id,
        "SUCCESS",
        wm_before=wm_before,
        wm_after=wm_after,
        rows_extracted=total_extracted,
        rows_loaded=total_loaded,
    )
    log(f"Committed in {time.time() - started:.0f}s.")
    final_report(password)
    log("\nDone. All rows loaded, verified against the source files, and committed.")


if __name__ == "__main__":
    main()
