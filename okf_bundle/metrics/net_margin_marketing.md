---
okf_version: "0.3"
concept_id: "metric.net_margin.marketing"
concept_type: "metric"
canonical_name: "Net Margin"
department: "Marketing"
trust_tier: "draft"
owner: "growth-analytics@acme-example.internal"
freshness_sla_hours: 72
last_verified_at: "2026-11-10T00:00:00Z"
source_tables:
  - "fact_orders"
formula_expression: "(SUM(gross_revenue) - SUM(cogs) - SUM(marketing_cac_allocated)) / NULLIF(SUM(gross_revenue), 0)"
certified_sql: |
  SELECT
    ROUND(
      (SUM(gross_revenue) - SUM(cogs) - SUM(marketing_cac_allocated))
      / NULLIF(SUM(gross_revenue), 0),
      4
    ) AS net_margin
  FROM fact_orders
  WHERE order_status = 'completed'
---

# Net Margin (Marketing — Draft)

## Business Definition
Growth team campaign-adjusted margin subtracting allocated marketing CAC from gross revenue and COGS. Does not deduct discounts or refunds.

## Governance Notes
- **DRAFT ONLY**: Conflicts with Finance's certified `metric.net_margin.finance`. Requires steward resolution before executive reporting.
