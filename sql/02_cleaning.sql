-- Builds the clean layer from staging. Staging is only ever read.
-- clean.non_product_codes is filled by src/clean.py before this file runs.

DROP VIEW IF EXISTS clean.product_sales;
DROP VIEW IF EXISTS clean.default_lines;
DROP TABLE IF EXISTS clean.transactions;

CREATE TABLE clean.transactions AS
WITH overlap AS (
    -- The overlap starts where the second sheet begins.
    SELECT min(invoice_date) AS starts_at
    FROM staging.raw_transactions
    WHERE source_sheet = 'Year 2010-2011'
),
without_overlap AS (
    -- Drop the first sheet's copy of the overlap period only.
    SELECT r.*
    FROM staging.raw_transactions AS r
    CROSS JOIN overlap AS o
    WHERE NOT (r.source_sheet = 'Year 2009-2010' AND r.invoice_date >= o.starts_at)
),
numbered AS (
    -- Number identical rows within a sheet; the first one is the original.
    SELECT w.*,
           row_number() OVER (
               PARTITION BY source_sheet, invoice, stock_code, description,
                            quantity, invoice_date, price, customer_id, country
               ORDER BY source_row
           ) AS copy_number
    FROM without_overlap AS w
)
SELECT
    n.source_sheet,
    n.source_row,
    n.invoice,
    upper(btrim(n.stock_code))          AS stock_code,
    n.description,
    n.quantity,
    n.invoice_date,
    n.price,
    n.customer_id,
    n.country,
    n.quantity * n.price                AS line_value,
    n.copy_number > 1                   AS is_repeat,
    upper(n.invoice) LIKE 'C%'          AS is_cancellation,
    n.customer_id IS NOT NULL           AS has_customer,
    CASE
        WHEN n.price > 0              THEN NULL
        WHEN n.price < 0              THEN 'negative price (bad debt adjustment)'
        WHEN n.quantity < 0           THEN 'zero price, stock reduction'
        WHEN n.description IS NULL    THEN 'zero price, no description'
        WHEN n.customer_id IS NULL    THEN 'zero price, no customer'
        ELSE 'zero price, known customer'
    END                                 AS price_issue,
    CASE
        -- Standard product codes are five digits plus optional letters.
        WHEN upper(btrim(n.stock_code)) ~ '^[0-9]{5}[A-Z]*$' THEN 'product'
        ELSE coalesce(c.code_group, 'unmapped')
    END                                 AS code_group
FROM numbered AS n
LEFT JOIN clean.non_product_codes AS c
       ON c.stock_code = upper(btrim(n.stock_code));

ALTER TABLE clean.transactions ADD PRIMARY KEY (source_sheet, source_row);

-- Default analysis set: repeats are excluded, but stay in the table above.
-- 02b_reversals.sql then flags reversed sales and applies the exclusions.
CREATE VIEW clean.default_lines AS
SELECT * FROM clean.transactions WHERE NOT is_repeat;
