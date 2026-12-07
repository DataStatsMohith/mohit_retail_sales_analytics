# CV bullets (honest versions)

The draft claim of a "15% improvement" is dropped. There was no experiment or
baseline behind it, and the win-back scenario in insights.md shows the
realistic upside is under 1% of yearly net sales.

## Suggested bullets

- Built an end-to-end analytics pipeline for 1.07M retail transactions
  (PostgreSQL, Python, Power BI): staged raw Excel data, applied documented
  cleaning rules and modelled a star schema, with row counts and £ totals
  reconciled at every step and 32 automated tests.
- Found and handled data quality issues, including 22,523 overlapping rows
  across two sheets, repeated lines, cancellations and manual credits that
  reversed earlier sales, so reported net sales (£18.86M) stayed reliable.
- Segmented 5,850 customers using RFM analysis, finding that the top 20%
  generated 77% of identified net sales and flagging 733 lapsing repeat
  customers for win-back testing.
- Built a two-page Power BI dashboard (KPIs, monthly trend, category, country
  and customer segments) with every total checked against SQL; found year 2
  net sales up 1.4% driven by order value, not order count.

## Notes for interviews

- "1.07M transactions" is the raw row count (1,067,371). Not all of them are
  product sales after cleaning.
- Test count: update to the number shown by `python -m pytest`.
- Categories are derived from keywords, not supplied. Say so if asked.
- No cost data: results are about sales, not profit.
- The win-back figures are a scenario with stated assumptions, not a forecast.
