---
okf_version: "0.3"
concept_id: "metric.active_customer.finance"
concept_type: "metric"
canonical_name: "Active Customer"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-20T00:00:00Z"
source_tables:
  - "dim_customers"
  - "fact_orders"
formula_expression: "COUNT(DISTINCT dim_customers.customer_id) WHERE is_churned = 0 AND EXISTS completed order in last 90 days"
certified_sql: |
  SELECT COUNT(DISTINCT c.customer_id) AS active_customers
  FROM dim_customers c
  INNER JOIN fact_orders o ON c.customer_id = o.customer_id
  WHERE c.is_churned = 0
    AND o.order_status = 'completed'
    AND o.order_date >= date('2026-12-28', '-90 days')
---

# Active Customer (Finance — Certified)

## Business Definition
A non-churned customer (`is_churned = 0`) with at least one `completed` order within the trailing 90-day window.

## Governance Notes
- Authoritative definition for revenue-backed active customer counts.
