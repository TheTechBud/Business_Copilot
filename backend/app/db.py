"""
db.py - SQLAlchemy 2.0 Connection Pool & Read-Only Connection Dependency (T3.2).
"""

from typing import Generator
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, Connection
from sqlalchemy.exc import OperationalError, DBAPIError

from app.config import settings
from app.errors import DatabaseUnavailableError, QueryTimeoutError

logger = logging.getLogger("app.db")

_engine: Engine | None = None


def get_engine() -> Engine:
    """Returns the singleton engine or creates it if not initialized."""
    global _engine
    if _engine is None:
        _engine = create_engine(
            settings.database_url,
            pool_size=5,
            max_overflow=2,
            pool_pre_ping=True,
            pool_timeout=10,
            execution_options={"isolation_level": "AUTOCOMMIT"}
        )
    return _engine


def close_engine() -> None:
    """Disposes connection pool during shutdown."""
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None


def ping_db() -> bool:
    """Executes a fast 1-second ping query for health checks."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            return True
    except Exception as e:
        logger.warning(f"Database ping failed: {e}")
        return False


def get_db() -> Generator[Connection, None, None]:
    """
    FastAPI dependency that yields a connection in a guaranteed READ ONLY transaction.
    Catches connection failures and statement timeouts, transforming them into AppErrors.
    """
    engine = get_engine()
    try:
        with engine.connect() as conn:
            # Enforce read-only transaction at session level
            conn.execute(text("BEGIN TRANSACTION READ ONLY;"))
            try:
                yield conn
            finally:
                conn.execute(text("ROLLBACK;"))
    except OperationalError as oe:
        msg = str(oe).lower()
        if "canceling statement due to statement timeout" in msg or "query_timeout" in msg:
            raise QueryTimeoutError("Query execution exceeded statement timeout.")
        raise DatabaseUnavailableError(f"Database connection error: {oe}")
    except DBAPIError as de:
        msg = str(de).lower()
        if "timeout" in msg:
            raise QueryTimeoutError("Query execution exceeded statement timeout.")
        raise DatabaseUnavailableError(f"Database operational failure: {de}")
