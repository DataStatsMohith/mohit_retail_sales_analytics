-- Finds product sales that were reversed by a manual ("M") credit.
-- A candidate has the same customer and the same amount, and the credit comes
-- after the sale. It is either one sale line or the total of a whole invoice.
-- Only one-to-one candidates are flagged. Nothing is deleted.

CREATE TEMP TABLE credits ON COMMIT DROP AS
SELECT source_sheet, source_row, invoice, customer_id, invoice_date, -line_value AS amount
FROM clean.default_lines
WHERE code_group = 'manual' AND is_cancellation AND line_value < 0
  AND customer_id IS NOT NULL;

CREATE TEMP TABLE sale_lines ON COMMIT DROP AS
SELECT source_sheet, source_row, invoice, customer_id, invoice_date,
       stock_code, price, line_value, code_group = 'product' AS is_product
FROM clean.default_lines
WHERE NOT is_cancellation AND price > 0 AND quantity > 0
  AND customer_id IS NOT NULL;

CREATE INDEX ON sale_lines (customer_id, line_value);
CREATE INDEX ON sale_lines (customer_id, invoice);
ANALYZE credits;
ANALYZE sale_lines;

-- One row for each sale line inside each candidate.
CREATE TEMP TABLE candidates ON COMMIT DROP AS
WITH invoice_totals AS (
    SELECT customer_id, invoice, max(invoice_date) AS invoice_date, sum(line_value) AS total
    FROM sale_lines
    GROUP BY customer_id, invoice
    HAVING count(*) > 1
)
SELECT c.source_sheet AS credit_sheet, c.source_row AS credit_row,
       c.invoice AS credit_invoice, c.customer_id, c.invoice_date AS credit_date,
       c.amount AS credit_amount,
       'line' AS match_type, s.source_sheet || ':' || s.source_row AS candidate_id,
       s.invoice AS sale_invoice, s.source_sheet AS sale_sheet, s.source_row AS sale_row,
       s.invoice_date AS sale_date, s.stock_code, s.price, s.line_value, s.is_product
FROM credits c
JOIN sale_lines s ON s.customer_id = c.customer_id AND s.line_value = c.amount
                 AND s.invoice_date < c.invoice_date
UNION ALL
SELECT c.source_sheet, c.source_row, c.invoice, c.customer_id, c.invoice_date, c.amount,
       'invoice', t.invoice,
       s.invoice, s.source_sheet, s.source_row,
       s.invoice_date, s.stock_code, s.price, s.line_value, s.is_product
FROM credits c
JOIN invoice_totals t ON t.customer_id = c.customer_id AND t.total = c.amount
                     AND t.invoice_date < c.invoice_date
JOIN sale_lines s ON s.customer_id = t.customer_id AND s.invoice = t.invoice;

-- Sale lines whose item (same customer and price) also has a later normal
-- cancellation: flagging these as well could deduct the same sale twice.
CREATE TEMP TABLE already_cancelled ON COMMIT DROP AS
SELECT DISTINCT m.sale_sheet, m.sale_row
FROM candidates m
JOIN clean.default_lines x
  ON x.customer_id = m.customer_id AND x.stock_code = m.stock_code
 AND x.price = m.price AND x.invoice_date > m.sale_date
WHERE x.is_cancellation AND x.code_group = 'product';

DROP TABLE IF EXISTS clean.manual_credit_matches;

CREATE TABLE clean.manual_credit_matches AS
WITH per_credit AS (
    SELECT credit_sheet, credit_row,
           count(DISTINCT (match_type, candidate_id)) AS candidate_count
    FROM candidates
    GROUP BY credit_sheet, credit_row
    HAVING bool_or(is_product)  -- credits that only match non-products change nothing
),
shared_lines AS (
    SELECT sale_sheet, sale_row
    FROM candidates
    GROUP BY sale_sheet, sale_row
    HAVING count(DISTINCT (credit_sheet, credit_row)) > 1
),
shared_credits AS (
    SELECT DISTINCT m.credit_sheet, m.credit_row
    FROM candidates m JOIN shared_lines USING (sale_sheet, sale_row)
),
cancelled_credits AS (
    SELECT DISTINCT m.credit_sheet, m.credit_row
    FROM candidates m JOIN already_cancelled USING (sale_sheet, sale_row)
),
judged AS (
    SELECT p.credit_sheet, p.credit_row,
           CASE
               WHEN p.candidate_count > 1    THEN 'more than one possible sale'
               WHEN s.credit_row IS NOT NULL THEN 'sale also matches another credit'
               WHEN x.credit_row IS NOT NULL THEN 'item also has a normal cancellation'
           END AS reason
    FROM per_credit p
    LEFT JOIN shared_credits s USING (credit_sheet, credit_row)
    LEFT JOIN cancelled_credits x USING (credit_sheet, credit_row)
)
SELECT m.*,
       CASE WHEN j.reason IS NULL THEN 'matched' ELSE 'ambiguous' END AS status,
       j.reason
FROM candidates m
JOIN judged j USING (credit_sheet, credit_row);

ALTER TABLE clean.transactions ADD COLUMN is_reversed boolean NOT NULL DEFAULT false;

UPDATE clean.transactions t
SET is_reversed = true
FROM clean.manual_credit_matches m
WHERE m.status = 'matched' AND m.is_product
  AND t.source_sheet = m.sale_sheet AND t.source_row = m.sale_row;

-- Recreated so that the view picks up is_reversed.
CREATE OR REPLACE VIEW clean.default_lines AS
SELECT * FROM clean.transactions WHERE NOT is_repeat;

-- Approved exclusions: bad prices and non-product codes. Reversed sales stay
-- visible here; net sales subtracts them.
CREATE VIEW clean.product_sales AS
SELECT * FROM clean.default_lines
WHERE price_issue IS NULL AND code_group = 'product';
