# Key findings

Source: UCI Online Retail II, UK-based online retailer, 1 December 2009 to
9 December 2011. Full tables: [analysis_results.md](analysis_results.md).

**Terms.** Net sales = gross sales, less cancellations, less sales reversed by a
manual credit. Year 1 = December 2009 to November 2010. Year 2 = December 2010
to November 2011. Product categories are **derived from keywords**; the source
data has none.

## 1. Overall performance
- Net sales over the whole period: **£18.86M** from 39,492 orders.
- Year 2 grew **1.4%** on year 1 (£9.15M to £9.28M).
- Orders fell 4.0% (19,732 to 18,944) while average order value rose 6.2%
  (£475.85 to £505.57). Growth came from larger orders, not more of them.
- Cancellations rose from 2.6% to 3.1% of gross sales.

## 2. Seasonality
- September to November produced 36% of net sales in year 1 and 38% in year 2.
- November is the peak month in both years (about £1.4M).
- December 2011 is partial. Comparing 1 to 9 December only: £440k in 2011
  against £401k in 2010 (**+9.8%**), with slightly fewer orders (816 vs 830).

## 3. Products and categories
- Top product by net sales: Regency Cakestand 3 Tier (£314k).
- Largest derived categories: Kitchen & Dining (22.6%), Home Decor (18.2%),
  Bags (10.2%).
- Growing: Bags +24%, Christmas & Seasonal +18%, Party +16%,
  Kitchen & Dining +13%.
- Declining: **Fashion & Accessories -44%** and **Candles & Lighting -14%**.
  - One product, the White Hanging Heart T-Light Holder, is 47% of the candle
    decline. Without it the category fell about 9%.
  - The ten largest falls account for about 63% of the fashion decline.
  - Both categories also sold fewer different products in year 2.

## 4. Countries
- The United Kingdom is **85%** of net sales.
- EIRE is second (£603k), but £567k of it comes from only **3 identified
  customers**, so losing one would matter.
- Australia grew from £28k to £137k, from a small base of 15 customers.

## 5. Customers
Based on the 86% of net sales that have a customer ID.
- 72% of customers ordered more than once.
- 64% of year 1 customers bought again in year 2.
- In a given later month, about 18 to 21% of a cohort buys.
- The top 20% of customers produce **77%** of net sales.

| Segment | Rule (R = days since last order, F = orders) | Customers | Share of sales |
|---|---|---|---|
| Champions | R up to 90, F 5+ | 1,610 | 74.9% |
| At risk | R over 180, F 3+ | 733 | 8.6% |
| Developing | R up to 90, F 2 to 4 | 908 | 5.5% |
| Loyal | R 91 to 180, F 5+ | 227 | 4.3% |
| Lapsed | R over 180, F 1 to 2 | 1,646 | 4.2% |
| Needs attention | R 91 to 180, F 1 to 4 | 359 | 1.7% |
| Recent one-time | R up to 90, F 1 | 367 | 0.8% |

## 6. Suggested actions
These are ideas to test. The data cannot show that any of them will work.
1. **Win back at-risk customers.** 733 customers who ordered at least three
   times have not bought for over six months.
2. **Protect the Champions**, who carry three quarters of identified sales.
3. **Review the Fashion & Accessories and candle ranges**, checking stock and
   discontinued lines first.
4. **Plan stock and campaigns for September to November.**

### What winning back might be worth (a scenario, not a forecast)
Assumes each returning customer spends half of the segment's median two-year
net sales (about £559) in a year.

| Share won back | Customers | Yearly value |
|---|---|---|
| 5% | 37 | about £20,000 |
| 10% | 73 | about £41,000 |
| 15% | 110 | about £61,000 |

Even the highest case is under 1% of yearly net sales. The draft claim of a 15%
improvement in sales is **not supported** and should not be used.

## Limits
- No cost data, so nothing here is about profit.
- No stock or marketing data, so the causes of a rise or fall are unknown.
- 13.6% of net sales have no customer ID.
- A customer's "first purchase" means first in this data; many in December 2009
  were probably existing customers, so that cohort is left out of retention.
- Segment thresholds are judgement calls.
- Large orders from a few customers, probably wholesalers, can move monthly and
  country figures.
