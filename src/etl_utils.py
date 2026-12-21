"""
etl_utils.py - Shared logging, bounded retry, and incremental filtering utilities for ETL scripts.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Sequence, TypeVar

import psycopg

T = TypeVar("T")


class _JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON for CloudWatch / log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_etl_logging(
    name: str,
    level: str | None = None,
    json_format: bool | None = None,
) -> logging.Logger:
    """Configure and return a structured logger for ETL modules."""
    resolved_level = (level or os.environ.get("LOG_LEVEL", "INFO")).upper()
    use_json = (
        json_format
        if json_format is not None
        else os.environ.get("LOG_FORMAT", "").lower() == "json"
    )

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, resolved_level, logging.INFO))
    logger.propagate = False

    handler = logging.StreamHandler()
    if use_json:
        handler.setFormatter(_JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
    logger.handlers = [handler]
    return logger


def retry_on_transient(
    fn: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay: float = 0.5,
    retryable: tuple[type[BaseException], ...] = (psycopg.OperationalError,),
    logger: logging.Logger | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """
    Execute `fn()` with bounded exponential backoff on transient failures.

    Deterministic errors (ValueError, IntegrityError, DataError, etc.) are raised immediately.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")

    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except retryable as exc:
            if attempt >= max_attempts:
                if logger:
                    logger.error("Exhausted %d attempts after transient error: %s", max_attempts, exc)
                raise
            delay = base_delay * (2 ** (attempt - 1))
            if logger:
                logger.warning(
                    "Transient error on attempt %d/%d (%s). Retrying in %.2fs...",
                    attempt,
                    max_attempts,
                    exc,
                    delay,
                )
            sleep_fn(delay)

    raise RuntimeError("Unreachable retry loop exit")


def connect_with_retry(
    password: str,
    db_settings: dict[str, Any],
    *,
    max_attempts: int = 3,
    base_delay: float = 0.5,
    logger: logging.Logger | None = None,
) -> psycopg.Connection:
    """Open a psycopg connection with bounded retry on transient OperationalError."""
    return retry_on_transient(
        lambda: psycopg.connect(password=password, **db_settings),
        max_attempts=max_attempts,
        base_delay=base_delay,
        retryable=(psycopg.OperationalError,),
        logger=logger,
    )


def yymmdd_to_date(value: int) -> date:
    """Convert an integer YYMMDD date (1900s century assumption, matching staging.yymmdd_to_date) to date."""
    return date(1900 + value // 10000, (value // 100) % 100, value % 100)


def date_to_yymmdd(d: date) -> int:
    """Convert a 19xx date back to its integer YYMMDD representation."""
    return (d.year - 1900) * 10000 + d.month * 100 + d.day


def compute_incremental_cutoff(watermark: int | None, lookback_days: int = 0) -> int | None:
    """
    Return the inclusive lower-bound YYMMDD watermark when `lookback_days > 0`, else None.

    When `lookback_days == 0`, callers use strict `row_wm > watermark`.
    """
    if lookback_days < 0:
        raise ValueError("lookback_days must be >= 0")
    if watermark is None or lookback_days == 0:
        return None
    return date_to_yymmdd(yymmdd_to_date(watermark) - timedelta(days=lookback_days))


def filter_incremental_rows(
    rows: Iterable[Sequence[Any]],
    date_col_idx: int,
    watermark: int | None,
    lookback_days: int = 0,
) -> tuple[list[list[Any]], int | None]:
    """
    Filter rows for incremental loading relative to `watermark`.

    * `lookback_days == 0` (default): strictly newer than watermark (`row_date > watermark`).
    * `lookback_days > 0`: include late-arriving rows dated on or after
      `watermark - lookback_days` so PK-based idempotent upserts catch late arrivals.

    Returns `(filtered_rows, new_max_watermark)`. If `watermark` is None, all non-null rows are kept.
    """
    cutoff_wm = compute_incremental_cutoff(watermark, lookback_days)

    kept: list[list[Any]] = []
    max_wm = watermark
    for row in rows:
        row_list = list(row)
        raw_val = row_list[date_col_idx]
        if raw_val is None:
            continue
        row_wm = int(raw_val)
        if watermark is not None:
            if lookback_days == 0 and row_wm <= watermark:
                continue
            if cutoff_wm is not None and row_wm < cutoff_wm:
                continue
        kept.append(row_list)
        if max_wm is None or row_wm > max_wm:
            max_wm = row_wm
    return kept, max_wm
