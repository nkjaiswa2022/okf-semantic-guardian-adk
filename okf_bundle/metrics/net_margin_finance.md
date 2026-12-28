---
okf_version: "0.3"
concept_id: "metric.net_margin.finance"
concept_type: "metric"
canonical_name: "Net Margin"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-20T00:00:00Z"
source_tables:
  - "fact_orders"
formula_expression: "(SUM(gross_revenue - discount_amount - refund_amount) - SUM(cogs)) / NULLIF(SUM(gross_revenue - discount_amount - refund_amount), 0)"
certified_sql: |
  SELECT
    ROUND(
      (SUM(gross_revenue - discount_amount - refund_amount) - SUM(cogs))
      / NULLIF(SUM(gross_revenue - discount_amount - refund_amount), 0),
      4
    ) AS net_margin
  FROM fact_orders
  WHERE order_status = 'completed'
---

# Net Margin (Finance — Certified)

## Business Definition
Net Margin measures profitability on completed orders after deducting customer discounts, refunds, and Cost of Goods Sold (COGS). Marketing acquisition costs (`marketing_cac_allocated`) are accounted for under OpEx and MUST NOT be deducted here.

## Governance Notes
- Authoritative KPI for board reporting and CFO dashboards.
- Only includes `order_status = 'completed'`.
