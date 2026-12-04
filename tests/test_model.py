"""Milestone 4 checks: star schema integrity, reconciliation and categories."""
import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from build_model import RULES_CSV, SPOT_CHECK_CSV, build  # noqa: E402
from db import connect  # noqa: E402


def one(query):
    with connect() as conn:
        return conn.execute(query).fetchone()


@pytest.fixture(scope="module", autouse=True)
def model():
    build()


def test_fact_matches_clean_product_sales():
    expected = one("""SELECT count(*), sum(line_value) FILTER (WHERE NOT is_reversed),
                             sum(quantity) FROM clean.product_sales""")
    assert one("SELECT count(*), sum(net_value), sum(quantity) FROM model.fact_sales") == expected


def test_value_columns_add_up():
    assert one("""SELECT count(*) FROM model.fact_sales
                  WHERE net_value <> gross_value + cancellation_value - reversed_value""") == (0,)


def test_keys_are_unique_and_there_are_no_orphans():
    # PostgreSQL enforces these; check the constraints are really in place.
    assert one("""SELECT count(*) FILTER (WHERE contype = 'p'),
                         count(*) FILTER (WHERE contype = 'f')
                  FROM pg_constraint
                  WHERE connamespace = 'model'::regnamespace
                    AND conrelid <> 'model.category_rules'::regclass""") == (5, 4)


def test_date_table_has_no_gaps():
    assert one("SELECT count(*) = max(date) - min(date) + 1 FROM model.dim_date") == (True,)


def test_only_the_last_month_is_marked_partial():
    assert one("""SELECT array_agg(DISTINCT year_month) FROM model.dim_date
                  WHERE is_partial_month""") == (["2011-12"],)


def test_every_product_has_a_known_category():
    with open(RULES_CSV, newline="", encoding="utf-8") as f:
        allowed = {row["category"] for row in csv.DictReader(f)} | {"Other"}
    with connect() as conn:
        used = {r[0] for r in conn.execute("SELECT DISTINCT derived_category FROM model.dim_product")}
    assert used <= allowed
    assert one("""SELECT count(*) FROM model.dim_product
                  WHERE (derived_category = 'Other') <> (matched_keyword IS NULL)""") == (0,)


def test_spot_check_still_matches_the_current_rules():
    # If rules change, the reviewed sample is out of date and must be redone.
    with open(SPOT_CHECK_CSV, newline="", encoding="utf-8") as f:
        reviewed = {r["stock_code"]: r["derived_category"] for r in csv.DictReader(f)}
    with connect() as conn:
        current = dict(conn.execute(
            "SELECT stock_code, derived_category FROM model.dim_product WHERE stock_code = ANY(%s)",
            (list(reviewed),)).fetchall())
    assert current == reviewed


def test_rebuilding_gives_the_same_result():
    query = """SELECT count(*), sum(net_value), sum(product_key::bigint), sum(customer_key::bigint)
               FROM model.fact_sales"""
    before = one(query)
    build()
    assert one(query) == before
