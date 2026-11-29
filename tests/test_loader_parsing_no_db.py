"""
test_loader_parsing_no_db.py - Unit tests for loader file parsing and validation logic without a live DB (T2.3).
Verifies:
  - Header mismatch errors
  - Field count mismatch (short or long rows)
  - Non-numeric parsing error with line number
  - Empty field conversion to None (NULL)
"""

import csv
import io
from decimal import Decimal, InvalidOperation
import pytest


def parse_in_memory_csv(csv_text: str, expected_columns: list[tuple[str, str]]) -> tuple[list[list], dict]:
    """Extracted parsing core replicating load_raw_data.load_table logic."""
    numeric_types = {"smallint", "integer", "bigint", "numeric"}
    db_columns = [name for name, _ in expected_columns]
    numeric = {name for name, data_type in expected_columns if data_type in numeric_types}

    handle = io.StringIO(csv_text)
    reader = csv.reader(handle, delimiter=";", quotechar='"')
    header = [name.strip().lower() for name in next(reader)]

    if sorted(header) != sorted(db_columns):
        raise ValueError(f"Header {header} does not match table columns {db_columns}.")

    numeric_positions = [(i, name) for i, name in enumerate(header) if name in numeric]
    sums = {name: Decimal(0) for _, name in numeric_positions}
    parsed_rows = []

    for row in reader:
        if len(row) != len(header):
            raise ValueError(f"Line {reader.line_num}: {len(row)} fields, expected {len(header)}.")

        values = [value if value != "" else None for value in row]
        for position, name in numeric_positions:
            val = values[position]
            if val is None:
                continue
            try:
                sums[name] += Decimal(val)
            except InvalidOperation:
                raise ValueError(f"Line {reader.line_num}, column {name}: {val!r} is not a number.")

        parsed_rows.append(values)

    return parsed_rows, sums


def test_loader_header_mismatch_raises_value_error():
    csv_text = "account_id;bad_col\n1;2\n"
    expected = [("account_id", "integer"), ("district_id", "integer")]
    with pytest.raises(ValueError, match="does not match table columns"):
        parse_in_memory_csv(csv_text, expected)


def test_loader_short_row_raises_value_error_with_line_number():
    csv_text = "account_id;district_id;date\n1;10;930101\n2;20\n"
    expected = [("account_id", "integer"), ("district_id", "integer"), ("date", "integer")]
    with pytest.raises(ValueError, match="Line 3: 2 fields, expected 3"):
        parse_in_memory_csv(csv_text, expected)


def test_loader_non_numeric_value_raises_value_error_with_line_and_column():
    csv_text = "account_id;amount\n1;100.50\n2;not_a_number\n"
    expected = [("account_id", "integer"), ("amount", "numeric")]
    with pytest.raises(ValueError, match="Line 3, column amount: 'not_a_number' is not a number"):
        parse_in_memory_csv(csv_text, expected)


def test_loader_empty_values_become_none_and_sums_match():
    csv_text = "account_id;k_symbol;amount\n1;;100.50\n2;\" \";200.00\n3;;50.00\n"
    expected = [("account_id", "integer"), ("k_symbol", "text"), ("amount", "numeric")]
    rows, sums = parse_in_memory_csv(csv_text, expected)

    assert len(rows) == 3
    assert rows[0][1] is None          # truly empty -> None (becomes NULL)
    assert rows[1][1] == " "           # space stays space
    assert rows[2][1] is None
    assert sums["amount"] == Decimal("350.50")
    assert sums["account_id"] == Decimal("6")
