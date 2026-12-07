"""Milestone 5 checks: key figures recalculated a second way.

The views use SQL over the star schema. These tests start from the clean layer
instead and recalculate in pandas, so a wrong join or filter shows up.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from analyse import build  # noqa: E402
from db import connect  # noqa: E402

PENNY = 0.01


def frame(query):
    with connect() as conn:
        cursor = conn.execute(query)
        return pd.DataFrame(cursor.fetchall(), columns=[c.name for c in cursor.description])


@pytest.fixture(scope="module")
def lines():
    build()
    df = frame("""SELECT invoice, stock_code, invoice_date, customer_id, country,
                         line_value::float8 AS value, is_cancellation, is_reversed
                  FROM clean.product_sales""")
    df["net"] = df["value"].where(~df["is_reversed"], 0.0)
    df["purchase"] = ~df["is_cancellation"] & ~df["is_reversed"]
    df["month"] = df["invoice_date"].dt.strftime("%Y-%m")
    return df


def view(name, key):
    df = frame(f"SELECT * FROM analysis.{name}").set_index(key)
    return df


def test_headline_kpis(lines):
    kpis = view("kpis", "period").loc["All data"]
    assert float(kpis["net_sales"]) == pytest.approx(lines["net"].sum(), abs=PENNY)
    assert float(kpis["net_sales"]) == pytest.approx(18_864_967.28, abs=PENNY)  # cleaning log
    assert kpis["orders"] == lines.loc[lines["purchase"], "invoice"].nunique()
    assert kpis["known_customers"] == lines.loc[lines["purchase"], "customer_id"].nunique()


def test_periods_add_up_to_the_total():
    kpis = view("kpis", "period")
    parts = kpis.loc[["Year 1", "Year 2", "Dec 2011 (partial)"], "net_sales"].sum()
    assert parts == kpis.loc["All data", "net_sales"]


def test_monthly_net_sales(lines):
    sql = view("monthly", "year_month")["net_sales"].astype(float)
    pandas_ = lines.groupby("month")["net"].sum()
    pd.testing.assert_series_equal(sql.sort_index(), pandas_.sort_index(),
                                   check_names=False, atol=PENNY, rtol=0)


def test_product_ranking_and_category_totals(lines):
    top = frame("""SELECT stock_code, net_sales::float8 AS net FROM analysis.products
                   ORDER BY net_sales DESC, stock_code LIMIT 10""")
    expected = lines.groupby("stock_code")["net"].sum().sort_values(ascending=False).head(10)
    assert list(top["stock_code"]) == list(expected.index)
    assert top["net"].to_numpy() == pytest.approx(expected.to_numpy(), abs=PENNY)

    categories = view("categories", "derived_category")["net_sales"].astype(float)
    assert categories.sum() == pytest.approx(lines["net"].sum(), abs=PENNY)


def test_country_net_sales(lines):
    sql = view("countries", "country")["net_sales"].astype(float)
    pandas_ = lines.groupby("country")["net"].sum()
    pd.testing.assert_series_equal(sql.sort_index(), pandas_.sort_index(),
                                   check_names=False, atol=PENNY, rtol=0)


def test_rfm_values(lines):
    known = lines.dropna(subset=["customer_id"])
    bought = known[known["purchase"]]
    expected = pd.DataFrame({
        "recency_days": (pd.Timestamp("2011-12-10")
                         - bought.groupby("customer_id")["invoice_date"].max().dt.normalize()
                         ).dt.days,
        "frequency": bought.groupby("customer_id")["invoice"].nunique(),
    })
    expected["monetary"] = known.groupby("customer_id")["net"].sum().reindex(expected.index)
    expected.index = expected.index.astype(int)

    sql = view("rfm", "customer_id").sort_index()
    expected = expected.sort_index()
    assert list(sql.index) == list(expected.index)
    assert (sql["recency_days"].to_numpy() == expected["recency_days"].to_numpy()).all()
    assert (sql["frequency"].to_numpy() == expected["frequency"].to_numpy()).all()
    assert sql["monetary"].astype(float).to_numpy() == pytest.approx(
        expected["monetary"].to_numpy(), abs=PENNY)


def test_segments_cover_every_customer_once():
    assert view("segments", "segment")["customers"].sum() == len(view("rfm", "customer_id"))


def test_cohort_retention(lines):
    bought = lines[lines["purchase"]].dropna(subset=["customer_id"])
    months = bought["invoice_date"].dt.to_period("M")
    first = months.groupby(bought["customer_id"]).min()
    after = (months - bought["customer_id"].map(first)).apply(lambda offset: offset.n)
    cohorts = bought["customer_id"].map(first)
    wanted = (cohorts > pd.Period("2009-12", "M")) & (after == 1) & (months < pd.Period("2011-12", "M"))
    pandas_count = bought.loc[wanted, "customer_id"].nunique()

    sql_count = frame("""SELECT sum(active_customers) AS n FROM analysis.cohort_retention
                         WHERE cohort > DATE '2009-12-01' AND months_after = 1""")["n"][0]
    assert sql_count == pandas_count
    # Month 0 of every cohort is the whole cohort.
    assert frame("""SELECT count(*) AS n FROM analysis.cohort_retention
                    WHERE months_after = 0 AND active_customers <> cohort_size""")["n"][0] == 0


def test_rfm_links_to_the_customer_dimension():
    # Power BI needs a key with no blanks and no duplicates to link the two.
    rfm = frame("SELECT customer_key, customer_id FROM analysis.rfm")
    assert rfm["customer_key"].notna().all()
    assert rfm["customer_key"].is_unique
    dim = frame("SELECT customer_key, customer_id FROM model.dim_customer")
    joined = rfm.merge(dim, on="customer_key", suffixes=("_rfm", "_dim"))
    assert len(joined) == len(rfm)
    assert (joined["customer_id_rfm"] == joined["customer_id_dim"]).all()
