-- Analysis views over the star schema.
--
-- Definitions used throughout:
--   net sales : gross sales + cancellations - sales reversed by a manual credit
--   order     : an invoice that is not a cancellation and not reversed
--   year 1    : Dec 2009 to Nov 2010
--   year 2    : Dec 2010 to Nov 2011
-- Both years are 12 full months. December 2011 is partial (data ends on the
-- 9th), so it is in neither year.

DROP SCHEMA IF EXISTS analysis CASCADE;
CREATE SCHEMA analysis;

CREATE VIEW analysis.sales AS
SELECT f.*,
       d.date, d.year_month, d.is_partial_month,
       date_trunc('month', d.date)::date AS month_start,
       CASE
           WHEN d.date <  DATE '2010-12-01' THEN 'Year 1'
           WHEN d.date <  DATE '2011-12-01' THEN 'Year 2'
       END AS period,
       NOT f.is_cancellation AND NOT f.is_reversed AS is_purchase,
       p.stock_code, p.description, p.derived_category,
       c.customer_id, c.is_known,
       k.country
FROM model.fact_sales f
JOIN model.dim_date d     USING (date_key)
JOIN model.dim_product p  USING (product_key)
JOIN model.dim_customer c USING (customer_key)
JOIN model.dim_country k  USING (country_key);

CREATE VIEW analysis.kpis AS
SELECT coalesce(period, CASE WHEN grouping(period) = 1 THEN 'All data'
                             ELSE 'Dec 2011 (partial)' END)       AS period,
       sum(gross_value)                                           AS gross_sales,
       sum(cancellation_value)                                    AS cancellations,
       sum(reversed_value)                                        AS reversed_sales,
       sum(net_value)                                             AS net_sales,
       count(DISTINCT invoice) FILTER (WHERE is_purchase)         AS orders,
       round(sum(gross_value - reversed_value)
             / count(DISTINCT invoice) FILTER (WHERE is_purchase), 2) AS avg_order_value,
       count(DISTINCT customer_id) FILTER (WHERE is_purchase)     AS known_customers,
       round(100 * -sum(cancellation_value) / sum(gross_value), 2) AS cancellation_pct,
       round(100 * sum(net_value) FILTER (WHERE is_known) / sum(net_value), 1)
                                                                  AS known_customer_pct
FROM analysis.sales
GROUP BY GROUPING SETS ((period), ());

CREATE VIEW analysis.monthly AS
SELECT year_month,
       bool_or(is_partial_month)                              AS is_partial_month,
       sum(net_value)                                         AS net_sales,
       count(DISTINCT invoice) FILTER (WHERE is_purchase)     AS orders,
       count(DISTINCT customer_id) FILTER (WHERE is_purchase) AS known_customers
FROM analysis.sales
GROUP BY year_month;

-- The fair way to look at December 2011: the same nine days a year earlier.
CREATE VIEW analysis.early_december AS
SELECT to_char(date, 'YYYY')                              AS year,
       sum(net_value)                                     AS net_sales,
       count(DISTINCT invoice) FILTER (WHERE is_purchase) AS orders
FROM analysis.sales
WHERE extract(month FROM date) = 12 AND extract(day FROM date) <= 9
  AND date >= DATE '2010-12-01'
GROUP BY 1;

CREATE VIEW analysis.products AS
SELECT stock_code, description, derived_category,
       sum(net_value)                                              AS net_sales,
       coalesce(sum(net_value) FILTER (WHERE period = 'Year 1'), 0) AS year_1,
       coalesce(sum(net_value) FILTER (WHERE period = 'Year 2'), 0) AS year_2,
       sum(quantity) FILTER (WHERE NOT is_reversed)                AS net_units
FROM analysis.sales
GROUP BY stock_code, description, derived_category;

CREATE VIEW analysis.categories AS
SELECT derived_category,
       sum(net_sales) AS net_sales,
       round(100 * sum(net_sales) / sum(sum(net_sales)) OVER (), 1) AS share_pct,
       sum(year_1) AS year_1,
       sum(year_2) AS year_2,
       round(100 * (sum(year_2) - sum(year_1)) / nullif(sum(year_1), 0), 1) AS change_pct,
       count(*) FILTER (WHERE year_1 > 0) AS products_selling_year_1,
       count(*) FILTER (WHERE year_2 > 0) AS products_selling_year_2
FROM analysis.products
GROUP BY derived_category;

CREATE VIEW analysis.countries AS
SELECT country,
       sum(net_value) AS net_sales,
       round(100 * sum(net_value) / sum(sum(net_value)) OVER (), 1) AS share_pct,
       coalesce(sum(net_value) FILTER (WHERE period = 'Year 1'), 0) AS year_1,
       coalesce(sum(net_value) FILTER (WHERE period = 'Year 2'), 0) AS year_2,
       count(DISTINCT invoice) FILTER (WHERE is_purchase)           AS orders,
       count(DISTINCT customer_id) FILTER (WHERE is_purchase)       AS known_customers
FROM analysis.sales
GROUP BY country;

-- One row per known customer and month in which they bought.
CREATE VIEW analysis.customer_months AS
SELECT DISTINCT customer_id, month_start
FROM analysis.sales
WHERE is_known AND is_purchase;

-- Cohort = month of a customer's first purchase in this data. Only complete
-- months are measured, so December 2011 is left out.
CREATE VIEW analysis.cohort_retention AS
WITH firsts AS (
    SELECT customer_id, min(month_start) AS cohort
    FROM analysis.customer_months GROUP BY customer_id
),
sizes AS (
    SELECT cohort, count(*) AS cohort_size FROM firsts GROUP BY cohort
),
offsets AS (
    SELECT s.cohort, s.cohort_size, n AS months_after,
           (s.cohort + make_interval(months => n))::date AS month_start
    FROM sizes s CROSS JOIN generate_series(0, 23) AS n
    WHERE s.cohort + make_interval(months => n) < DATE '2011-12-01'
),
active AS (
    SELECT f.cohort, m.month_start, count(*) AS customers
    FROM analysis.customer_months m JOIN firsts f USING (customer_id)
    GROUP BY f.cohort, m.month_start
)
SELECT o.cohort, o.cohort_size, o.months_after,
       coalesce(a.customers, 0) AS active_customers
FROM offsets o
LEFT JOIN active a USING (cohort, month_start);

-- RFM for known customers, measured on 10 December 2011 (the day after the
-- data ends). Fixed bands are used so each score has a plain meaning.
CREATE VIEW analysis.rfm AS
WITH base AS (
    SELECT customer_id,
           DATE '2011-12-10' - max(date) FILTER (WHERE is_purchase) AS recency_days,
           count(DISTINCT invoice) FILTER (WHERE is_purchase)       AS frequency,
           sum(net_value)                                           AS monetary
    FROM analysis.sales
    WHERE is_known
    GROUP BY customer_id
    HAVING count(*) FILTER (WHERE is_purchase) > 0
),
scored AS (
    SELECT *,
           CASE WHEN recency_days <= 30  THEN 5 WHEN recency_days <= 90  THEN 4
                WHEN recency_days <= 180 THEN 3 WHEN recency_days <= 365 THEN 2
                ELSE 1 END AS r_score,
           CASE WHEN frequency >= 10 THEN 5 WHEN frequency >= 5 THEN 4
                WHEN frequency >= 3  THEN 3 WHEN frequency  = 2 THEN 2
                ELSE 1 END AS f_score,
           ceil(5 * cume_dist() OVER (ORDER BY monetary))::int AS m_score
    FROM base
)
-- customer_key lets Power BI link this view to dim_customer without blanks.
SELECT c.customer_key, s.*,
       CASE
           WHEN r_score >= 4 AND f_score >= 4 THEN 'Champions'
           WHEN r_score = 3  AND f_score >= 4 THEN 'Loyal'
           WHEN r_score <= 2 AND f_score >= 3 THEN 'At risk'
           WHEN r_score >= 4 AND f_score >= 2 THEN 'Developing'
           WHEN r_score >= 4                  THEN 'Recent one-time'
           WHEN r_score = 3                   THEN 'Needs attention'
           ELSE 'Lapsed'
       END AS segment
FROM scored AS s
JOIN model.dim_customer AS c USING (customer_id);

CREATE VIEW analysis.segments AS
SELECT segment,
       count(*) AS customers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS customer_pct,
       sum(monetary) AS net_sales,
       round(100 * sum(monetary) / sum(sum(monetary)) OVER (), 1) AS sales_pct,
       round(avg(monetary), 2) AS avg_net_per_customer,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY monetary)::numeric(12,2)
           AS median_net_per_customer,
       round(avg(recency_days)) AS avg_recency_days,
       round(avg(frequency), 1) AS avg_orders
FROM analysis.rfm
GROUP BY segment;
