"""Load every Excel row into staging.raw_transactions. Safe to rerun."""
from decimal import Decimal

import openpyxl

from db import PROJECT_ROOT, connect
from profile_raw import RAW_FILE

SCHEMA_SQL = PROJECT_ROOT / "sql" / "01_staging.sql"

COPY_SQL = """
COPY staging.raw_transactions (
    source_sheet, source_row, invoice, stock_code, description,
    quantity, invoice_date, price, customer_id, country
) FROM STDIN
"""


def text(value):
    return None if value is None else str(value)


def whole_number(value):
    """Convert 13085.0 to 13085, but stop rather than silently drop decimals."""
    if value is None:
        return None
    if value != int(value):
        raise ValueError(f"Expected a whole number, got {value!r}")
    return int(value)


def money(value):
    return None if value is None else Decimal(str(value))


def read_rows(path):
    """Yield one tuple per data row, from every sheet."""
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        for sheet in book.worksheets:
            rows = sheet.iter_rows(min_row=2, values_only=True)
            for number, row in enumerate(rows, start=2):
                invoice, code, desc, qty, date, price, customer, country = row
                yield (
                    sheet.title, number, text(invoice), text(code), text(desc),
                    whole_number(qty), date, money(price),
                    whole_number(customer), text(country),
                )
    finally:
        book.close()


def load():
    """Empty the table and refill it in one transaction.

    If anything fails, PostgreSQL rolls back and the previous data stays.
    """
    with connect() as conn:  # commits on success, rolls back on error
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        conn.execute("TRUNCATE staging.raw_transactions")
        with conn.cursor().copy(COPY_SQL) as copy:
            for row in read_rows(RAW_FILE):
                copy.write_row(row)
        return conn.execute(
            "SELECT source_sheet, count(*) FROM staging.raw_transactions "
            "GROUP BY source_sheet ORDER BY source_sheet"
        ).fetchall()


def main():
    counts = load()
    for sheet, rows in counts:
        print(f"{sheet}: {rows:,} rows")
    print(f"Total: {sum(rows for _, rows in counts):,} rows")


if __name__ == "__main__":
    main()
