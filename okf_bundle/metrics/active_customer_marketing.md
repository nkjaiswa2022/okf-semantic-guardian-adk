---
okf_version: "0.3"
concept_id: "metric.active_customer.marketing"
concept_type: "metric"
canonical_name: "Active Customer"
department: "Marketing"
trust_tier: "draft"
owner: "growth-analytics@acme-example.internal"
freshness_sla_hours: 72
last_verified_at: "2026-11-15T00:00:00Z"
source_tables:
  - "dim_customers"
formula_expression: "COUNT(DISTINCT customer_id) WHERE last_login_date >= date('2026-12-28', '-30 days')"
certified_sql: |
  SELECT COUNT(DISTINCT customer_id) AS active_customers
  FROM dim_customers
  WHERE last_login_date >= date('2026-12-28', '-30 days')
---

# Active Customer (Marketing — Draft)

## Business Definition
Any customer account with a product login in the trailing 30 days, regardless of completed purchases.

## Governance Notes
- **DRAFT ONLY**: Conflicts with `metric.active_customer.finance`.
