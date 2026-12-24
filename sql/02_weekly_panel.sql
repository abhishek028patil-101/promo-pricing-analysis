-- Analysis panel: clean rows, one promotion mechanic per row, and discount depth.
-- The 0.95 below is the 5% price-cut threshold.

CREATE OR REPLACE VIEW excluded_rows AS
SELECT *,
       CASE WHEN price IS NULL OR base_price IS NULL THEN 'missing price'
            WHEN price <= 0 OR base_price <= 0       THEN 'zero or negative price'
            WHEN units IS NULL OR units <= 0         THEN 'no units'
       END AS reason
FROM fact_sales
WHERE price IS NULL OR base_price IS NULL OR price <= 0 OR base_price <= 0 OR units IS NULL OR units <= 0;

CREATE OR REPLACE TABLE weekly_panel AS
SELECT f.week_end, w.week_index, w.year, w.month,
       f.store_id, s.segment, s.state,
       f.upc, p.product, p.manufacturer, p.category, p.sub_category,
       f.units, f.revenue, f.price, f.base_price,
       greatest(0, 1 - f.price / f.base_price) AS depth,
       f.feature, f.display, f.tpr_only,
       CASE WHEN f.feature = 1 AND f.display = 1 THEN 'Feature + display'
            WHEN f.display = 1                   THEN 'Display only'
            WHEN f.feature = 1                   THEN 'Feature only'
            WHEN f.tpr_only = 1 OR f.price <= 0.95 * f.base_price THEN 'Price cut only'
            ELSE 'No promotion'
       END AS mechanic
FROM fact_sales f
JOIN dim_product p USING (upc)
JOIN dim_store   s USING (store_id)
JOIN dim_week    w USING (week_end)
WHERE f.price > 0 AND f.base_price > 0 AND f.units > 0;
