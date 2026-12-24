-- Star schema: three dimensions and one fact table.
-- Grain of fact_sales: one row per store x product x week.

CREATE OR REPLACE TABLE dim_product AS
SELECT DISTINCT ON (upc)
       CAST(UPC AS BIGINT)         AS upc,
       trim(DESCRIPTION) || ' ' || trim(CAST(PRODUCT_SIZE AS VARCHAR)) AS product,
       trim(MANUFACTURER)          AS manufacturer,
       trim(CATEGORY)              AS category,
       trim(SUB_CATEGORY)          AS sub_category,
       trim(CAST(PRODUCT_SIZE AS VARCHAR)) AS size
FROM raw_products
ORDER BY upc;

-- A store listed under two price segments keeps one row, otherwise joins would double its sales.
CREATE OR REPLACE TABLE dim_store AS
SELECT CAST(STORE_ID AS BIGINT)          AS store_id,
       min(trim(STORE_NAME))             AS store,
       min(trim(ADDRESS_CITY_NAME))      AS city,
       min(trim(ADDRESS_STATE_PROV_CODE)) AS state,
       min(trim(SEG_VALUE_NAME))         AS segment,
       count(DISTINCT SEG_VALUE_NAME)    AS n_segments_in_source
FROM raw_stores
GROUP BY 1;

CREATE OR REPLACE TABLE fact_sales AS
SELECT CAST(WEEK_END_DATE AS DATE)  AS week_end,
       CAST(STORE_NUM AS BIGINT)    AS store_id,
       CAST(UPC AS BIGINT)          AS upc,
       CAST(UNITS AS DOUBLE)        AS units,
       CAST(HHS AS DOUBLE)          AS households,
       CAST(SPEND AS DOUBLE)        AS revenue,
       CAST(PRICE AS DOUBLE)        AS price,
       CAST(BASE_PRICE AS DOUBLE)   AS base_price,
       CAST(FEATURE AS INTEGER)     AS feature,
       CAST(DISPLAY AS INTEGER)     AS display,
       CAST(TPR_ONLY AS INTEGER)    AS tpr_only
FROM raw_transactions;

CREATE OR REPLACE TABLE dim_week AS
SELECT DISTINCT week_end,
       year(week_end)    AS year,
       quarter(week_end) AS quarter,
       month(week_end)   AS month,
       dense_rank() OVER (ORDER BY week_end) AS week_index
FROM (SELECT DISTINCT week_end FROM fact_sales);
