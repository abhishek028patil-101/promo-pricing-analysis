-- Questions a category manager would ask, answered in plain SQL. Notebook 01 runs these one by one.

-- name: category_overview
SELECT category,
       count(DISTINCT upc)                                             AS products,
       round(sum(revenue))                                             AS revenue,
       round(100.0 * sum(revenue) FILTER (mechanic <> 'No promotion') / sum(revenue), 1) AS pct_revenue_on_promo,
       round(100.0 * count(*)     FILTER (mechanic <> 'No promotion') / count(*), 1)     AS pct_weeks_on_promo
FROM weekly_panel GROUP BY 1 ORDER BY revenue DESC;

-- name: manufacturer_share
SELECT category, manufacturer, round(sum(revenue)) AS revenue,
       round(100.0 * sum(revenue) / sum(sum(revenue)) OVER (PARTITION BY category), 1) AS pct_share,
       rank() OVER (PARTITION BY category ORDER BY sum(revenue) DESC) AS rank_in_category
FROM weekly_panel GROUP BY 1, 2 ORDER BY category, rank_in_category;

-- name: mechanic_use
SELECT mechanic, count(*) AS store_product_weeks,
       round(100 * avg(depth), 1) AS avg_discount_pct,
       round(avg(units), 1)       AS avg_units
FROM weekly_panel GROUP BY 1 ORDER BY store_product_weeks DESC;

-- name: year_on_year
WITH y AS (SELECT category, year, sum(revenue) AS revenue, count(DISTINCT week_end) AS weeks
           FROM weekly_panel GROUP BY 1, 2)
SELECT category, year, weeks, round(revenue / weeks) AS revenue_per_week,
       round(100.0 * (revenue / weeks) / lag(revenue / weeks) OVER (PARTITION BY category ORDER BY year) - 100, 1) AS pct_change
FROM y WHERE weeks >= 50  -- 2012 holds a single week
ORDER BY category, year;
