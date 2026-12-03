"""Milestone 1 checks: data present, columns as expected, database reachable."""
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from db import connect  # noqa: E402
from profile_raw import RAW_FILE  # noqa: E402

EXPECTED_COLUMNS = [
    "Invoice", "StockCode", "Description", "Quantity",
    "InvoiceDate", "Price", "Customer ID", "Country",
]


def test_every_sheet_has_expected_columns():
    book = openpyxl.load_workbook(RAW_FILE, read_only=True)
    try:
        for sheet in book.worksheets:
            header = list(next(sheet.iter_rows(max_row=1, values_only=True)))
            assert header == EXPECTED_COLUMNS, sheet.title
    finally:
        book.close()


def test_database_connection():
    with connect() as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)
