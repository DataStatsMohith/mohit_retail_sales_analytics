"""Build the star schema and write docs/category_report.md. Safe to rerun."""
import csv

from clean import markdown_table
from db import PROJECT_ROOT, connect

MODEL_SQL = PROJECT_ROOT / "sql" / "03_model.sql"
ANALYSIS_SQL = PROJECT_ROOT / "sql" / "04_analysis.sql"
RULES_CSV = PROJECT_ROOT / "data" / "reference" / "category_rules.csv"
SPOT_CHECK_CSV = PROJECT_ROOT / "docs" / "category_spot_check.csv"
REPORT = PROJECT_ROOT / "docs" / "category_report.md"

# Shares use sales value before cancellations, excluding reversed sales,
# so that a product with large returns cannot distort the percentages.
SALES = "sum(f.gross_value - f.reversed_value)"

COVERAGE = f"""
WITH per_product AS (
    SELECT p.product_key, p.derived_category <> 'Other' AS categorised,
           count(*) AS line_count, {SALES} AS sales
    FROM model.fact_sales f JOIN model.dim_product p USING (product_key)
    GROUP BY p.product_key, p.derived_category
)
SELECT 'Products' AS "Measure",
       round(100.0 * count(*) FILTER (WHERE categorised) / count(*), 1)::text || '%'
           AS "Categorised" FROM per_product
UNION ALL SELECT 'Sales lines',
       round(100.0 * sum(line_count) FILTER (WHERE categorised) / sum(line_count), 1)::text || '%'
       FROM per_product
UNION ALL SELECT 'Sales value',
       round(100.0 * sum(sales) FILTER (WHERE categorised) / sum(sales), 1)::text || '%'
       FROM per_product
"""

BY_CATEGORY = f"""
SELECT p.derived_category AS "Derived category",
       count(DISTINCT p.product_key) AS "Products",
       count(*) AS "Lines",
       {SALES} AS "Sales £",
       round(100 * {SALES} / sum({SALES}) OVER (), 1)::text || '%' AS "Share",
       sum(f.net_value) AS "Net £"
FROM model.fact_sales f JOIN model.dim_product p USING (product_key)
GROUP BY 1 ORDER BY 4 DESC
"""

TOP_OTHER = f"""
SELECT p.stock_code AS "Code", p.description AS "Description", {SALES} AS "Sales £"
FROM model.fact_sales f JOIN model.dim_product p USING (product_key)
WHERE p.derived_category = 'Other'
GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 25
"""


TOP_PRODUCTS = f"""
SELECT p.stock_code AS "Code", p.description AS "Description",
       p.derived_category AS "Derived category", {SALES} AS "Sales £"
FROM model.fact_sales f JOIN model.dim_product p USING (product_key)
GROUP BY 1, 2, 3 ORDER BY 4 DESC LIMIT 30
"""


def build():
    """Rebuild the model schema in one transaction."""
    with open(RULES_CSV, newline="", encoding="utf-8") as f:
        rules = [(int(r["priority"]), r["category"], r["keywords"]) for r in csv.DictReader(f)]
    with connect() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS model")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS model.category_rules (
                priority integer PRIMARY KEY,
                category text NOT NULL,
                keywords text NOT NULL
            )""")
        conn.execute("TRUNCATE model.category_rules")
        conn.cursor().executemany("INSERT INTO model.category_rules VALUES (%s, %s, %s)", rules)
        conn.execute(MODEL_SQL.read_text(encoding="utf-8"))
        # Rebuilding the model drops the analysis views, so recreate them.
        conn.execute(ANALYSIS_SQL.read_text(encoding="utf-8"))


def verdict_counts(verdicts):
    judged = [v.strip().lower() for v in verdicts]
    return ", ".join(f"{judged.count(v)} {v}" for v in ("correct", "debatable", "wrong", "other"))


def spot_check_section():
    """Summarise the reviewed sample, if it has been created."""
    if not SPOT_CHECK_CSV.exists():
        return ["Not reviewed yet."]
    with open(SPOT_CHECK_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    lines = [
        f"A fixed random sample of {len(rows)} products. Full list and a column for "
        "your own review: [category_spot_check.csv](category_spot_check.csv).", "",
    ]
    judged = [r for r in rows if r["claude_verdict"].strip()]
    lines.append(f"- Claude (AI) review, {len(judged)} judged: " +
                 verdict_counts(r["claude_verdict"] for r in judged))

    human = [r for r in rows if r["your_verdict"].strip()]
    if not human:
        lines.append("- Human review: not done yet")
        return lines
    lines.append(f"- Human review, {len(human)} judged: " +
                 verdict_counts(r["your_verdict"] for r in human))

    # Say exactly what the human review did and did not cover.
    flagged = ("wrong", "debatable")
    only_flagged = all(r["claude_verdict"] in flagged for r in human)
    agreed = sum(r["your_verdict"].strip() == r["claude_verdict"].strip() for r in human)
    scope = "rows Claude had marked wrong or debatable" if only_flagged else "sampled rows"
    lines += ["", (
        f"**Scope of the human review:** the project owner reviewed only {len(human)} "
        f"{scope}, and agreed with Claude on {agreed} of them. The other "
        f"{len(rows) - len(human)} verdicts are Claude's alone and have not been checked "
        "by a person, so this is not an independent measure of accuracy."
    )]
    return lines


def report():
    parts = [
        "# Derived category report",
        "Generated by src/build_model.py. **Categories are derived from keywords in "
        "product descriptions; the source data has none.** Coverage is the share that "
        "received a category, not the share that is correct.",
    ]
    with connect() as conn:
        for title, query in [("Coverage", COVERAGE), ("By category", BY_CATEGORY),
                             ("Largest products left in Other", TOP_OTHER),
                             ("Top 30 products by sales", TOP_PRODUCTS)]:
            parts += [f"## {title}", markdown_table(conn.execute(query))]
    parts += ["## Spot check", "\n".join(spot_check_section())]
    text = "\n\n".join(parts) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    return text


def main():
    build()
    print(report())


if __name__ == "__main__":
    main()
