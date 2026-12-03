-- Staging holds the Excel rows as they are. No cleaning happens here.
CREATE SCHEMA IF NOT EXISTS staging;

CREATE TABLE IF NOT EXISTS staging.raw_transactions (
    source_sheet text      NOT NULL,  -- which Excel sheet the row came from
    source_row   integer   NOT NULL,  -- Excel row number (row 1 is the header)
    invoice      text,                -- text because cancellations start with C
    stock_code   text,                -- text because some codes contain letters
    description  text,
    quantity     integer,
    invoice_date timestamp,
    price        numeric,             -- numeric avoids rounding errors in money
    customer_id  integer,
    country      text,
    PRIMARY KEY (source_sheet, source_row)
);
