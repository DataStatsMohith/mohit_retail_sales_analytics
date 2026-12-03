"""Milestone 2 checks: staging matches Excel, and reloading adds no duplicates.

pandas reads the Excel file here, separately from the loader, so the two
act as a cross-check on each other.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from db import connect  # noqa: E402
from load_staging import load  # noqa: E402
from profile_raw import RAW_FILE  # noqa: E402

SUMMARY_SQL = """
SELECT source_sheet,
       count(*),
       sum(quantity),
       sum(quantity * price),
       count(*) - count(customer_id),
       count(*) - count(description),
       min(invoice_date),
       max(invoice_date)
FROM staging.raw_transactions
GROUP BY source_sheet
"""


def database_summary():
    with connect() as conn:
        return {row[0]: row[1:] for row in conn.execute(SUMMARY_SQL).fetchall()}


@pytest.fixture(scope="module")
def excel():
    return pd.read_excel(RAW_FILE, sheet_name=None)


def test_staging_matches_each_excel_sheet(excel):
    db = database_summary()
    assert set(db) == set(excel)
    for name, df in excel.items():
        rows, quantity, value, no_customer, no_desc, first, last = db[name]
        assert rows == len(df), name
        assert quantity == df["Quantity"].sum(), name
        assert float(value) == pytest.approx((df["Quantity"] * df["Price"]).sum(), abs=0.01), name
        assert no_customer == df["Customer ID"].isna().sum(), name
        assert no_desc == df["Description"].isna().sum(), name
        assert first == df["InvoiceDate"].min(), name
        assert last == df["InvoiceDate"].max(), name


def test_rerunning_load_adds_no_duplicates():
    load()
    before = database_summary()
    load()
    assert database_summary() == before
