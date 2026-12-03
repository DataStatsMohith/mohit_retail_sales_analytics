"""Milestone 3 checks: the clean layer reconciles to staging."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clean import build  # noqa: E402
from db import connect  # noqa: E402

# A fingerprint of every staging value: it changes if any row changes.
FINGERPRINT = """
SELECT count(*), sum(hashtextextended(r::text, 0))
FROM staging.raw_transactions AS r
"""


def one(query):
    with connect() as conn:
        return conn.execute(query).fetchone()


@pytest.fixture(scope="module", autouse=True)
def staging_before():
    before = one(FINGERPRINT)
    build()
    return before


def test_staging_is_not_edited(staging_before):
    assert one(FINGERPRINT) == staging_before


def test_only_first_sheet_overlap_rows_are_removed():
    missing = """
        SELECT r.source_sheet, r.invoice_date
        FROM staging.raw_transactions r
        LEFT JOIN clean.transactions c USING (source_sheet, source_row)
        WHERE c.source_row IS NULL
    """
    count, sheets, earliest = one(
        f"SELECT count(*), array_agg(DISTINCT source_sheet), min(invoice_date) FROM ({missing}) m")
    second_start = one("""SELECT min(invoice_date) FROM staging.raw_transactions
                          WHERE source_sheet = 'Year 2010-2011'""")[0]
    assert count == 22_523
    assert sheets == ["Year 2009-2010"]
    assert earliest >= second_start


def test_rows_and_value_reconcile():
    rows, value = one("SELECT count(*), sum(quantity * price) FROM staging.raw_transactions")
    clean_rows, clean_value = one("SELECT count(*), sum(line_value) FROM clean.transactions")
    removed_rows, removed_value = one("""
        SELECT count(*), sum(r.quantity * r.price)
        FROM staging.raw_transactions r
        LEFT JOIN clean.transactions c USING (source_sheet, source_row)
        WHERE c.source_row IS NULL""")
    assert rows == clean_rows + removed_rows
    assert value == clean_value + removed_value

    default_rows, default_value = one("SELECT count(*), sum(line_value) FROM clean.default_lines")
    repeat_rows, repeat_value = one(
        "SELECT count(*), sum(line_value) FROM clean.transactions WHERE is_repeat")
    assert clean_rows == default_rows + repeat_rows
    assert clean_value == default_value + repeat_value


def test_default_set_has_no_identical_rows():
    assert one("""
        SELECT count(*) FROM (
            SELECT 1 FROM staging.raw_transactions r
            JOIN clean.default_lines c USING (source_sheet, source_row)
            GROUP BY r.source_sheet, r.invoice, r.stock_code, r.description, r.quantity,
                     r.invoice_date, r.price, r.customer_id, r.country
            HAVING count(*) > 1
        ) d""") == (0,)


def test_every_code_and_price_is_classified():
    assert one("SELECT count(*) FROM clean.transactions WHERE code_group = 'unmapped'") == (0,)
    assert one("""SELECT count(*) FROM clean.transactions
                  WHERE (price <= 0) <> (price_issue IS NOT NULL)""") == (0,)


def test_rebuilding_gives_the_same_result():
    query = "SELECT count(*), sum(line_value), count(*) FILTER (WHERE is_repeat) FROM clean.transactions"
    before = one(query)
    build()
    assert one(query) == before


def test_every_listed_code_exists_in_the_data():
    # Catches typos in data/reference/non_product_codes.csv.
    assert one("""
        SELECT count(*) FROM clean.non_product_codes c
        WHERE NOT EXISTS (SELECT 1 FROM clean.transactions t WHERE t.stock_code = c.stock_code)
    """) == (0,)


def test_known_reversed_sale_is_flagged_and_kept():
    assert one("""SELECT count(*), bool_and(is_reversed), sum(line_value)
                  FROM clean.transactions WHERE invoice = '556444'""") == (1, True, 38970)


def test_flagged_sales_are_one_to_one_with_a_later_credit():
    # Every flagged line is a product sale with a matched credit raised later.
    assert one("""
        SELECT count(*) FROM clean.transactions t
        WHERE t.is_reversed AND (
            t.is_cancellation OR t.is_repeat OR t.code_group <> 'product'
            OR (SELECT count(*) FROM clean.manual_credit_matches m
                WHERE m.status = 'matched' AND m.sale_sheet = t.source_sheet
                  AND m.sale_row = t.source_row AND m.customer_id = t.customer_id
                  AND m.credit_date > t.invoice_date) <> 1)""") == (0,)
    # Each matched credit has one candidate, whose lines add up to the credit.
    assert one("""
        SELECT count(*) FROM (
            SELECT 1 FROM clean.manual_credit_matches WHERE status = 'matched'
            GROUP BY credit_sheet, credit_row, credit_amount
            HAVING count(DISTINCT (match_type, candidate_id)) <> 1
                OR sum(line_value) <> credit_amount) bad""") == (0,)


def test_ambiguous_matches_are_not_flagged():
    assert one("""
        SELECT count(*) FROM clean.manual_credit_matches m
        JOIN clean.transactions t
          ON t.source_sheet = m.sale_sheet AND t.source_row = m.sale_row
        WHERE m.status = 'ambiguous' AND t.is_reversed""") == (0,)


def test_final_net_sales_reconciles():
    # default set - bad prices - non-products - reversed sales = final net
    default, excluded, reversed_, net = one("""
        SELECT sum(line_value),
               coalesce(sum(line_value) FILTER (
                   WHERE price_issue IS NOT NULL OR code_group <> 'product'), 0),
               coalesce(sum(line_value) FILTER (WHERE is_reversed), 0),
               (SELECT sum(line_value) FROM clean.product_sales WHERE NOT is_reversed)
        FROM clean.default_lines""")
    assert default - excluded - reversed_ == net
