-- ============================================================================
-- Dashboard 4: Pricing, Discount Impact, Promotions & Margin Erosion Queries
-- Thames & Shire Wholesale Ltd (SYNTHETIC DATA)
-- ============================================================================

-- Q1: Discount Tier Impact on Gross Margin
SELECT
    CASE
        WHEN discount_pct = 0 THEN '0% (No Discount)'
        WHEN discount_pct <= 0.05 THEN '0.1% - 5.0%'
        WHEN discount_pct <= 0.10 THEN '5.1% - 10.0%'
        WHEN discount_pct <= 0.15 THEN '10.1% - 15.0%'
        WHEN discount_pct <= 0.25 THEN '15.1% - 25.0%'
        ELSE '>25% (Unapproved Exception)'
    END AS discount_band,
    COUNT(*) AS line_count,
    ROUND(SUM(line_revenue), 2) AS net_revenue_gbp,
    ROUND(SUM(discount_amount), 2) AS discount_cost_gbp,
    ROUND(SUM(gross_profit), 2) AS gross_profit_gbp,
    ROUND(SUM(gross_profit) / NULLIF(SUM(line_revenue), 0), 4) AS gross_margin_pct
FROM fact_sales
WHERE quantity > 0
GROUP BY discount_band
ORDER BY MIN(discount_pct);

-- Q2: Promotional vs Non-Promotional Sales Comparison by Category
SELECT
    category,
    CASE WHEN is_promo = 1 THEN 'Promotional' ELSE 'Baseline' END AS promo_flag,
    COUNT(*) AS line_items,
    ROUND(SUM(line_revenue), 2) AS net_revenue_gbp,
    ROUND(AVG(discount_pct), 4) AS avg_discount_pct,
    ROUND(SUM(gross_profit) / NULLIF(SUM(line_revenue), 0), 4) AS gross_margin_pct
FROM fact_sales
WHERE quantity > 0
GROUP BY category, promo_flag
ORDER BY category, promo_flag;

-- Q3: Price Increase Events vs Supplier Cost Inflation Pass-Through
SELECT
    effective_date,
    event_name,
    category,
    ROUND(AVG(cost_change_pct), 4) AS avg_cost_increase_pct,
    ROUND(AVG(price_change_pct), 4) AS avg_list_price_increase_pct,
    ROUND(AVG(price_change_pct - cost_change_pct), 4) AS passthrough_gap_pct,
    ROUND(AVG(list_margin_pct), 4) AS avg_post_event_list_margin
FROM fact_price_history
WHERE effective_date > '2025-01-01'
GROUP BY effective_date, event_name, category
ORDER BY effective_date, passthrough_gap_pct ASC;

-- Q4: Top 15 SKUs Requiring Pricing Intervention (by Estimated Annual GP Uplift)
SELECT
    sku,
    product_name,
    category,
    ROUND(rev_26, 2) AS rev_2026_gbp,
    ROUND(gm_25, 4) AS gm_2025,
    ROUND(gm_26, 4) AS gm_2026,
    CAST(gm_bps_change AS INTEGER) AS gm_bps_change,
    recommendation,
    ROUND(est_annual_gp_uplift_gbp, 0) AS est_annual_gp_uplift_gbp
FROM fact_pricing_recommendations
WHERE recommendation != 'Hold / Monitor'
ORDER BY est_annual_gp_uplift_gbp DESC
LIMIT 15;
