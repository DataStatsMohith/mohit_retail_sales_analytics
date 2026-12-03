"""Build the clean layer and write docs/cleaning_log.md. Safe to rerun."""
import csv

from db import PROJECT_ROOT, connect

CLEAN_SQL = PROJECT_ROOT / "sql" / "02_cleaning.sql"
REVERSALS_SQL = PROJECT_ROOT / "sql" / "02b_reversals.sql"
CODES_CSV = PROJECT_ROOT / "data" / "reference" / "non_product_codes.csv"
REPORT = PROJECT_ROOT / "docs" / "cleaning_log.md"

# Gross = non-cancellation lines; returns = cancellation lines; net = both.
VALUES = """
    count(*) AS "Rows",
    coalesce(sum(line_value) FILTER (WHERE NOT is_cancellation), 0) AS "Gross £",
    coalesce(sum(line_value) FILTER (WHERE is_cancellation), 0)     AS "Cancellations £",
    coalesce(sum(line_value), 0)                                    AS "Net £"
"""

RECONCILIATION = f"""
WITH s AS (
    SELECT quantity * price AS line_value, upper(invoice) LIKE 'C%' AS is_cancellation
    FROM staging.raw_transactions
),
staging_total AS (SELECT {VALUES} FROM s),
clean_total   AS (SELECT {VALUES} FROM clean.transactions),
repeat_total  AS (SELECT {VALUES} FROM clean.transactions WHERE is_repeat),
default_total AS (SELECT {VALUES} FROM clean.default_lines)
SELECT '1. Staging (all rows)' AS "Step", * FROM staging_total
UNION ALL
SELECT '2. Less: 2009-2010 copy of overlap', s."Rows" - c."Rows",
       s."Gross £" - c."Gross £", s."Cancellations £" - c."Cancellations £",
       s."Net £" - c."Net £"
FROM staging_total s, clean_total c
UNION ALL SELECT '3. Clean table (with repeats)', * FROM clean_total
UNION ALL SELECT '4. Less: repeats within a sheet', * FROM repeat_total
UNION ALL SELECT '5. Default set (without repeats)', * FROM default_total
ORDER BY 1
"""

EXCLUSIONS = f"""
SELECT '1. Default set (without repeats)' AS "Step", {VALUES} FROM clean.default_lines
UNION ALL SELECT '2. Less: zero or negative prices', {VALUES}
    FROM clean.default_lines WHERE price_issue IS NOT NULL
UNION ALL SELECT '3. Less: non-product codes (remaining)', {VALUES}
    FROM clean.default_lines WHERE price_issue IS NULL AND code_group <> 'product'
UNION ALL SELECT '4. Product sales, before reversals', {VALUES} FROM clean.product_sales
ORDER BY 1
"""

# Reversals are only identified on the default set (repeats already removed).
FINAL = " UNION ALL ".join(
    f"""SELECT '{label}' AS "Product sales",
        sum(line_value) FILTER (WHERE NOT is_cancellation) AS "Gross £",
        sum(line_value) FILTER (WHERE is_cancellation)     AS "Cancellations £",
        coalesce(-sum(line_value) FILTER (WHERE is_reversed), 0) AS "Reversed by manual credit £",
        coalesce(sum(line_value) FILTER (WHERE NOT is_reversed), 0) AS "Net £"
        FROM clean.transactions
        WHERE price_issue IS NULL AND code_group = 'product' {extra}"""
    for label, extra in [("Without repeats (default)", "AND NOT is_repeat"),
                         ("With repeats", "")]
)

MATCHES = """
SELECT credit_invoice AS "Credit", customer_id::text AS "Customer",
       credit_date::date AS "Credit date", credit_amount AS "Credit £",
       match_type AS "Match", string_agg(DISTINCT sale_invoice, ', ') AS "Sale invoice",
       credit_date::date - max(sale_date)::date AS "Days after sale",
       count(DISTINCT (match_type, candidate_id)) AS "Candidates",
       {extra}
FROM clean.manual_credit_matches
WHERE status = '{status}'
GROUP BY credit_sheet, credit_row, credit_invoice, customer_id, credit_date,
         credit_amount, match_type, reason
ORDER BY credit_amount DESC, credit_invoice
"""


LOWER_CONFIDENCE = """
SELECT count(*) AS "Single-line matches", sum(line_value) AS "Value £"
FROM clean.manual_credit_matches
WHERE status = 'matched' AND match_type = 'line' AND is_product
  AND credit_date::date > sale_date::date
"""

# Text shown above a section's table.
NOTES = {
    "Lower-confidence matches (kept flagged)": (
        "These are **lower-confidence inferences**: one sale line matched to a credit "
        "raised on a later day, with only the customer and amount in common. They could "
        "be coincidence. They stay flagged as reversed and are included in the matched "
        "table and final figures."
    ),
}

SECTIONS = [
    ("Reconciliation: staging to clean", RECONCILIATION),
    ("Zero or negative prices, by reason (default set, excluded from product sales)", """
        SELECT price_issue AS "Reason", count(*) AS "Rows",
               sum(quantity) AS "Units", sum(line_value) AS "Value £"
        FROM clean.default_lines WHERE price_issue IS NOT NULL
        GROUP BY 1 ORDER BY 2 DESC"""),
    ("Non-product codes by group (default set, excluded from product sales unless kept)", """
        SELECT code_group AS "Group", count(*) AS "Rows",
               coalesce(sum(line_value) FILTER (WHERE line_value > 0), 0) AS "Positive £",
               coalesce(sum(line_value) FILTER (WHERE line_value < 0), 0) AS "Negative £",
               sum(line_value) AS "Net £"
        FROM clean.default_lines WHERE code_group <> 'product'
        GROUP BY 1 ORDER BY 2 DESC"""),
    ("Every non-standard stock code (default set)", """
        SELECT t.stock_code AS "Code",
               coalesce(mode() WITHIN GROUP (ORDER BY t.description), '') AS "Most common description",
               count(*) AS "Rows",
               coalesce(sum(t.line_value) FILTER (WHERE t.line_value > 0), 0) AS "Positive £",
               coalesce(sum(t.line_value) FILTER (WHERE t.line_value < 0), 0) AS "Negative £",
               c.code_group AS "Group",
               CASE c.in_product_sales WHEN 'yes' THEN 'keep' ELSE 'exclude' END AS "Treatment"
        FROM clean.default_lines t
        JOIN clean.non_product_codes c USING (stock_code)
        GROUP BY t.stock_code, c.code_group, c.in_product_sales
        ORDER BY c.code_group, 3 DESC, 1"""),
    ("Exclusions from the default set", EXCLUSIONS),
    ("Sales reversed by a manual credit: matched",
     MATCHES.format(status="matched",
                    extra='sum(line_value) FILTER (WHERE is_product) AS "Product £ flagged"')),
    ("Lower-confidence matches (kept flagged)", LOWER_CONFIDENCE),
    ("Sales reversed by a manual credit: ambiguous, not flagged",
     MATCHES.format(status="ambiguous", extra='reason AS "Why ambiguous"')),
    ("Final reconciliation: product sales", FINAL),
    ("Customer coverage (product sales, without repeats or reversed sales)", f"""
        SELECT CASE WHEN has_customer THEN 'Known customer'
                    ELSE 'No customer ID' END AS "Customer", {VALUES}
        FROM clean.product_sales
        WHERE NOT is_reversed
        GROUP BY 1 ORDER BY 1"""),
]


def build():
    """Rebuild the clean layer in one transaction."""
    with open(CODES_CSV, newline="", encoding="utf-8") as f:
        codes = [(r["stock_code"], r["code_group"], r["in_product_sales"], r["reason"])
                 for r in csv.DictReader(f)]
    with connect() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS clean")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clean.non_product_codes (
                stock_code text PRIMARY KEY,
                code_group text NOT NULL,
                in_product_sales text NOT NULL CHECK (in_product_sales IN ('yes', 'no')),
                reason text NOT NULL
            )""")
        conn.execute("TRUNCATE clean.non_product_codes")
        conn.cursor().executemany(
            "INSERT INTO clean.non_product_codes VALUES (%s, %s, %s, %s)", codes)
        conn.execute(CLEAN_SQL.read_text(encoding="utf-8"))
        conn.execute(REVERSALS_SQL.read_text(encoding="utf-8"))


def show(value):
    if isinstance(value, int):
        return f"{value:,}"
    if hasattr(value, "as_tuple"):  # Decimal money
        return f"{value:,.2f}"
    return str(value).replace("|", "/")


def markdown_table(cursor):
    names = [column.name for column in cursor.description]
    lines = ["| " + " | ".join(names) + " |", "|" + "---|" * len(names)]
    lines += ["| " + " | ".join(show(v) for v in row) + " |" for row in cursor.fetchall()]
    return "\n".join(lines)


def report():
    parts = ["# Cleaning log", "Generated by src/clean.py. Staging is never edited."]
    with connect() as conn:
        for title, query in SECTIONS:
            # No parameters are passed, so a % in the SQL is taken literally.
            parts.append(f"## {title}")
            if title in NOTES:
                parts.append(NOTES[title])
            parts.append(markdown_table(conn.execute(query)))
    text = "\n\n".join(parts) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    return text


def main():
    build()
    print(report())


if __name__ == "__main__":
    main()
