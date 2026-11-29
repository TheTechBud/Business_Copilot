"""
test_data_access_no_db.py - Unit tests for database reading and writing logic without requiring a live PostgreSQL DB (T2.3).
Uses mock/fake cursors to test parsing, edge-case failure messages, and type conversions.
"""

from decimal import Decimal
import pytest
import pandas as pd
from psycopg.types.json import Jsonb

from ml import data_access


class FakeColumn:
    def __init__(self, name):
        self.name = name


class FakeCursor:
    def __init__(self, description, rows):
        self.description = [FakeColumn(name) for name in description]
        self.rows = rows
        self.executed_queries = []
        self.executemany_args = []

    def execute(self, query, params=None):
        self.executed_queries.append((query, params))
        return self

    def executemany(self, query, seq_of_params):
        self.executemany_args.append((query, seq_of_params))
        return self

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


def test_frame_converts_decimal_to_float():
    desc = ["loan_id", "loan_amount", "status_code"]
    rows = [
        (1, Decimal("10000.50"), "A"),
        (2, Decimal("25000.00"), "B"),
        (3, None, "D"),
    ]
    cur = FakeCursor(desc, rows)
    df = data_access._frame(cur, "SELECT ...")

    assert len(df) == 3
    assert df["loan_id"].tolist() == [1, 2, 3]
    assert df["status_code"].tolist() == ["A", "B", "D"]
    assert df["loan_amount"].dtype == float
    assert df["loan_amount"].iloc[0] == pytest.approx(10000.50)
    assert pd.isna(df["loan_amount"].iloc[2])


def test_frame_handles_empty_result_gracefully():
    desc = ["col1", "col2"]
    rows = []
    cur = FakeCursor(desc, rows)
    df = data_access._frame(cur, "SELECT ...")
    assert len(df) == 0
    assert list(df.columns) == ["col1", "col2"]
