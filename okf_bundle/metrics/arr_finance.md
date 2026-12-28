---
okf_version: "0.3"
concept_id: "metric.arr.finance"
concept_type: "metric"
canonical_name: "Annual Recurring Revenue (ARR)"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-22T00:00:00Z"
source_tables:
  - "fact_subscriptions"
formula_expression: "SUM(mrr) * 12 WHERE status = 'active'"
certified_sql: |
  SELECT ROUND(SUM(mrr) * 12, 2) AS arr_usd
  FROM fact_subscriptions
  WHERE status = 'active'
---

# Annual Recurring Revenue (ARR)

## Business Definition
Annualized Monthly Recurring Revenue across all currently `active` customer subscriptions. Excludes `paused` and `cancelled` subscriptions.
