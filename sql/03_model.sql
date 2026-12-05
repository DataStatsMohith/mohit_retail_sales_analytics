-- Star schema built from clean.product_sales (approved exclusions applied,
-- repeats left out). One fact table, four dimensions.
-- model.category_rules is filled by src/build_model.py before this file runs.

-- The analysis views read these tables; 04_analysis.sql recreates them.
DROP SCHEMA IF EXISTS analysis CASCADE;

DROP TABLE IF EXISTS model.fact_sales, model.dim_date, model.dim_product,
                     model.dim_customer, model.dim_country;

CREATE TABLE model.dim_date AS
SELECT to_char(d, 'YYYYMMDD')::int         AS date_key,
       d::date                             AS date,
       extract(year FROM d)::int           AS year,
       extract(quarter FROM d)::int        AS quarter,
       extract(month FROM d)::int          AS month_number,
       to_char(d, 'Mon')                   AS month_name,
       to_char(d, 'YYYY-MM')               AS year_month,
       extract(isodow FROM d)::int         AS weekday_number,
       to_char(d, 'Dy')                    AS weekday_name,
       -- The data stops part-way through its last month.
       date_trunc('month', d) = date_trunc('month', b.last_sale)
           AND b.last_sale::date < (date_trunc('month', b.last_sale)
                                    + interval '1 month - 1 day')::date
                                           AS is_partial_month
FROM (SELECT min(invoice_date) AS first_sale, max(invoice_date) AS last_sale
      FROM clean.product_sales) AS b,
     generate_series(date_trunc('month', b.first_sale),
                     date_trunc('month', b.last_sale) + interval '1 month - 1 day',
                     interval '1 day') AS d;

-- One row per product. The category is DERIVED from keywords in the
-- description; the source data has no category.
CREATE TABLE model.dim_product AS
WITH products AS (
    SELECT stock_code,
           btrim(regexp_replace(mode() WITHIN GROUP (ORDER BY description),
                                '\s+', ' ', 'g')) AS description
    FROM clean.product_sales
    GROUP BY stock_code
)
SELECT row_number() OVER (ORDER BY p.stock_code)::int AS product_key,
       p.stock_code,
       p.description,
       coalesce(r.category, 'Other')                  AS derived_category,
       r.matched_keyword
FROM products AS p
LEFT JOIN LATERAL (
    -- The rule with the lowest priority number wins.
    SELECT category,
           -- The outer brackets make [1] the whole matched word.
           lower((regexp_match(p.description, '\m((?:' || keywords || '))\M', 'i'))[1])
               AS matched_keyword
    FROM model.category_rules
    WHERE p.description ~* ('\m(?:' || keywords || ')\M')
    ORDER BY priority
    LIMIT 1
) AS r ON true;

-- Key 0 stands for sales with no customer ID.
CREATE TABLE model.dim_customer AS
SELECT 0 AS customer_key, NULL::int AS customer_id,
       'No customer ID' AS customer_label, false AS is_known,
       NULL::date AS first_purchase_date
UNION ALL
SELECT row_number() OVER (ORDER BY customer_id)::int, customer_id,
       customer_id::text, true,
       min(invoice_date) FILTER (WHERE NOT is_cancellation AND NOT is_reversed)::date
FROM clean.product_sales
WHERE has_customer
GROUP BY customer_id;

CREATE TABLE model.dim_country AS
SELECT row_number() OVER (ORDER BY country)::int AS country_key, country
FROM (SELECT DISTINCT country FROM clean.product_sales) AS c;

-- Grain: one product line on one invoice.
-- net_value = gross_value + cancellation_value - reversed_value
CREATE TABLE model.fact_sales AS
SELECT s.source_sheet,
       s.source_row,
       s.invoice,
       to_char(s.invoice_date, 'YYYYMMDD')::int AS date_key,
       s.invoice_date                           AS invoice_datetime,
       p.product_key,
       coalesce(c.customer_key, 0)              AS customer_key,  -- 0 = no ID
       k.country_key,
       s.quantity,
       s.price                                  AS unit_price,
       s.is_cancellation,
       s.is_reversed,
       CASE WHEN s.is_cancellation THEN 0 ELSE s.line_value END AS gross_value,
       CASE WHEN s.is_cancellation THEN s.line_value ELSE 0 END AS cancellation_value,
       CASE WHEN s.is_reversed THEN s.line_value ELSE 0 END     AS reversed_value,
       CASE WHEN s.is_reversed THEN 0 ELSE s.line_value END     AS net_value
FROM clean.product_sales AS s
JOIN model.dim_product AS p USING (stock_code)
JOIN model.dim_country AS k USING (country)
LEFT JOIN model.dim_customer AS c USING (customer_id);

-- Keys and relationships. PostgreSQL rejects duplicates and orphan rows.
ALTER TABLE model.dim_date     ADD PRIMARY KEY (date_key);
ALTER TABLE model.dim_product  ADD PRIMARY KEY (product_key), ADD UNIQUE (stock_code);
ALTER TABLE model.dim_customer ADD PRIMARY KEY (customer_key), ADD UNIQUE (customer_id);
ALTER TABLE model.dim_country  ADD PRIMARY KEY (country_key), ADD UNIQUE (country);
ALTER TABLE model.fact_sales
    ADD PRIMARY KEY (source_sheet, source_row),
    ALTER COLUMN date_key SET NOT NULL,
    ALTER COLUMN product_key SET NOT NULL,
    ALTER COLUMN customer_key SET NOT NULL,
    ALTER COLUMN country_key SET NOT NULL,
    ADD FOREIGN KEY (date_key)     REFERENCES model.dim_date,
    ADD FOREIGN KEY (product_key)  REFERENCES model.dim_product,
    ADD FOREIGN KEY (customer_key) REFERENCES model.dim_customer,
    ADD FOREIGN KEY (country_key)  REFERENCES model.dim_country;
