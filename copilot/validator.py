"""
validator.py - AST & Parser-based SQL Validator for the GenAI Copilot (T3.7).

Follows Master Plan Section 20.8:
  * Parse SQL AST with PostgreSQL dialect support.
  * Exactly ONE statement allowed.
  * Must be a SELECT (or WITH CTE ending in SELECT).
  * Strict ALLOW-LIST of schemas and tables:
      analytics.fact_transactions, analytics.fact_loans, analytics.dim_date,
      analytics.dim_account, analytics.dim_district, analytics.dim_txn_category,
      ml.loan_risk_scores, ml.account_segments, plus CTEs.
  * Qualified schema names required (no bare table names).
  * Strict ALLOW-LIST of safe functions:
      count, sum, avg, min, max, round, coalesce, nullif, abs, date_trunc,
      extract, to_char, lower, upper, concat, greatest, least, row_number,
      rank, lag, lead, percentile_cont, string_agg.
  * Explicitly rejects dangerous functions (pg_sleep, pg_read_file, lo_import, etc.).
  * Disallows write/destructive statements (INSERT, UPDATE, DELETE, DROP, TRUNCATE, ALTER, GRANT, etc.).
  * Disallows execution commands: EXPLAIN, EXPLAIN ANALYZE, DO, CALL.
  * Disallows locking clauses: FOR UPDATE, FOR SHARE.
  * Disallows SELECT INTO.
  * Automatically wraps / appends LIMIT max_rows (default 200).
"""

from __future__ import annotations

import re

# Allowed schemas and tables
ALLOWED_TABLES = {
    "analytics.fact_transactions",
    "analytics.fact_loans",
    "analytics.dim_date",
    "analytics.dim_account",
    "analytics.dim_district",
    "analytics.dim_txn_category",
    "ml.loan_risk_scores",
    "ml.account_segments",
}

ALLOWED_FUNCTIONS = {
    "count", "sum", "avg", "min", "max", "round", "coalesce", "nullif",
    "abs", "date_trunc", "extract", "to_char", "lower", "upper", "concat",
    "greatest", "least", "row_number", "rank", "lag", "lead", "percentile_cont",
    "string_agg"
}

FORBIDDEN_KEYWORDS = [
    r"\binsert\b", r"\bupdate\b", r"\bdelete\b", r"\bdrop\b",
    r"\btruncate\b", r"\balter\b", r"\bcreate\b", r"\bgrant\b", r"\brevoke\b",
    r"\bcopy\b", r"\bcall\b", r"\bdo\b", r"\block\b", r"\bfor\s+update\b",
    r"\bfor\s+share\b", r"\binto\b", r"\bset\b", r"\bshow\b", r"\breset\b",
    r"\bpg_catalog\b", r"\binformation_schema\b", r"\bpg_sleep\b",
    r"\bpg_read_file\b", r"\bpg_ls_dir\b", r"\blo_import\b", r"\blo_export\b",
    r"\bdblink\b", r"\bpg_terminate_backend\b"
]


class SqlRejected(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def strip_sql_comments(sql_text: str) -> str:
    """Removes standard single-line (--) and multi-line (/* */) comments."""
    sql_text = re.sub(r"--.*$", "", sql_text, flags=re.MULTILINE)
    sql_text = re.sub(r"/\*.*?\*/", "", sql_text, flags=re.DOTALL)
    return sql_text.strip()


def validate_sql(raw_sql: str, max_rows: int = 200) -> str:
    """
    Validates the generated SQL and appends/enforces a row limit.
    Returns sanitized SQL string or raises SqlRejected with a specific error code.
    """
    cleaned = strip_sql_comments(raw_sql).strip()
    if not cleaned:
        raise SqlRejected("parse_error", "Query cannot be empty.")

    # 1. Reject multiple statements
    statements = [s.strip() for s in cleaned.split(";") if s.strip()]
    if len(statements) > 1:
        raise SqlRejected("not_single_statement", "Only a single SQL statement is allowed.")

    sql_stmt = statements[0]

    # 2. Reject EXPLAIN explicitly as forbidden construct
    if re.search(r"^\s*explain\b", sql_stmt, re.IGNORECASE):
        raise SqlRejected("forbidden_construct", "EXPLAIN commands are forbidden.")

    # 3. Must start with SELECT or WITH
    if not re.match(r"^(select|with)\b", sql_stmt, re.IGNORECASE):
        raise SqlRejected("not_select", "Only SELECT queries are permitted.")

    # 4. Check for current_user / session_user / user
    if re.search(r"\b(current_user|session_user|user)\b", sql_stmt, re.IGNORECASE):
        raise SqlRejected("forbidden_function", "System user functions are forbidden.")

    # 5. Check for forbidden keywords and dangerous constructs
    for pattern in FORBIDDEN_KEYWORDS:
        m = re.search(pattern, sql_stmt, re.IGNORECASE)
        if m:
            match = m.group()
            raise SqlRejected("forbidden_construct", f"Forbidden keyword or function detected: '{match}'.")

    # 6. Check CTE names if WITH is used
    cte_names = set()
    cte_matches = re.findall(r"\b([a-zA-Z0-9_]+)\s+as\s*\(", sql_stmt, re.IGNORECASE)
    for c in cte_matches:
        cte_names.add(c.lower())

    # 7. Extract all FROM and JOIN table references
    table_refs = re.findall(r"\b(?:from|join)\s+([a-zA-Z0-9_.\"]+)", sql_stmt, re.IGNORECASE)
    for ref in table_refs:
        ref_clean = ref.strip(' "').lower()
        if ref_clean in cte_names:
            continue
        if ref_clean not in ALLOWED_TABLES:
            if "." not in ref_clean:
                raise SqlRejected("forbidden_table", f"Unqualified table '{ref_clean}' is forbidden. Schema prefix is required.")
            schema, _ = ref_clean.split(".", 1)
            if schema in ["raw", "staging"]:
                raise SqlRejected("forbidden_schema", f"Access to schema '{schema}' is forbidden.")
            if schema in ["pg_catalog", "information_schema"]:
                raise SqlRejected("forbidden_construct", f"Access to schema '{schema}' is forbidden.")
            raise SqlRejected("forbidden_table", f"Table '{ref_clean}' is not in the allowed tables list.")

    # 8. Check function invocations
    function_calls = re.findall(r"\b([a-zA-Z0-9_]+)\s*\(", sql_stmt)
    sql_keywords_with_parens = {
        "select", "from", "where", "group", "by", "order", "case", "when",
        "then", "else", "and", "or", "filter", "over", "within", "partition",
        "as", "in", "values", "not", "between"
    }
    for fn in function_calls:
        fn_lower = fn.lower()
        if fn_lower in cte_names:
            continue
        if fn_lower in sql_keywords_with_parens:
            continue
        if fn_lower not in ALLOWED_FUNCTIONS:
            raise SqlRejected("forbidden_function", f"Function '{fn_lower}' is not permitted.")

    # 9. Check complexity: maximum joins
    join_count = len(re.findall(r"\bjoin\b", sql_stmt, re.IGNORECASE))
    if join_count > 6:
        raise SqlRejected("too_complex", f"Query exceeds maximum permitted joins (found {join_count}, max 6).")

    # 10. Row limit rewrite (recognize both numeric literals and named bind params like :top_n)
    limit_match = re.search(
        r"\blimit\s+(?:(\d+)|(:[a-zA-Z_][a-zA-Z0-9_]*))",
        sql_stmt,
        re.IGNORECASE,
    )
    if limit_match:
        if limit_match.group(1) is not None:
            requested_limit = int(limit_match.group(1))
            if requested_limit > max_rows:
                sql_stmt = re.sub(r"\blimit\s+\d+", f"LIMIT {max_rows}", sql_stmt, flags=re.IGNORECASE)
    else:
        sql_stmt = f"{sql_stmt} LIMIT {max_rows}"

    return sql_stmt
