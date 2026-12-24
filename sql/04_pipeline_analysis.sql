-- ============================================================================
-- Dashboard 3: Sales Pipeline & Rep Performance Queries
-- Thames & Shire Wholesale Ltd (SYNTHETIC DATA)
-- ============================================================================

-- Q1: Open Pipeline Summary by Stage (Expected vs Weighted Value)
SELECT
    stage,
    COUNT(*) AS opportunity_count,
    ROUND(AVG(probability), 2) AS stage_probability,
    ROUND(SUM(deal_value_gbp), 2) AS expected_revenue_gbp,
    ROUND(SUM(weighted_value_gbp), 2) AS weighted_pipeline_gbp
FROM fact_pipeline
WHERE status = 'Open'
GROUP BY stage
ORDER BY stage_probability ASC;

-- Q2: Overall Conversion Rate & Win/Loss by Customer Segment
SELECT
    customer_segment,
    COUNT(*) AS total_opportunities,
    SUM(CASE WHEN status = 'Closed Won' THEN 1 ELSE 0 END) AS won_count,
    SUM(CASE WHEN status = 'Closed Lost' THEN 1 ELSE 0 END) AS lost_count,
    SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) AS open_count,
    ROUND(1.0 * SUM(CASE WHEN status = 'Closed Won' THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN status IN ('Closed Won', 'Closed Lost') THEN 1 ELSE 0 END), 0), 4) AS win_conversion_rate,
    ROUND(SUM(CASE WHEN status = 'Closed Won' THEN deal_value_gbp ELSE 0 END), 2) AS won_value_gbp,
    ROUND(SUM(CASE WHEN status = 'Open' THEN weighted_value_gbp ELSE 0 END), 2) AS weighted_open_gbp
FROM fact_pipeline
GROUP BY customer_segment
ORDER BY won_value_gbp DESC;

-- Q3: Lost Opportunities Breakdown by Reason
SELECT
    lost_reason,
    COUNT(*) AS lost_deals,
    ROUND(SUM(deal_value_gbp), 2) AS lost_value_gbp,
    ROUND(AVG(deal_value_gbp), 2) AS avg_lost_deal_gbp
FROM fact_pipeline
WHERE status = 'Closed Lost'
GROUP BY lost_reason
ORDER BY lost_value_gbp DESC;

-- Q4: Sales Representative Leaderboard
SELECT
    p.sales_rep_name,
    p.region,
    r.role,
    r.annual_quota_gbp,
    COUNT(*) AS total_opps,
    SUM(CASE WHEN p.status = 'Closed Won' THEN 1 ELSE 0 END) AS won_deals,
    SUM(CASE WHEN p.status = 'Closed Lost' THEN 1 ELSE 0 END) AS lost_deals,
    ROUND(1.0 * SUM(CASE WHEN p.status = 'Closed Won' THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN p.status IN ('Closed Won', 'Closed Lost') THEN 1 ELSE 0 END), 0), 4) AS win_rate,
    ROUND(SUM(CASE WHEN p.status = 'Closed Won' THEN p.deal_value_gbp ELSE 0 END), 2) AS won_value_gbp,
    ROUND(SUM(CASE WHEN p.status = 'Open' THEN p.weighted_value_gbp ELSE 0 END), 2) AS weighted_open_pipeline_gbp,
    ROUND(AVG(CASE WHEN p.status = 'Closed Won' THEN p.sales_cycle_days END), 1) AS avg_win_cycle_days
FROM fact_pipeline p
JOIN dim_sales_reps r ON r.sales_rep_id = p.sales_rep_id
GROUP BY p.sales_rep_name, p.region, r.role, r.annual_quota_gbp
ORDER BY won_value_gbp DESC;
