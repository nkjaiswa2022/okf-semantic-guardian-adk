---
okf_version: "0.3"
concept_id: "table.fact_subscriptions"
concept_type: "table"
canonical_name: "fact_subscriptions"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-26T00:00:00Z"
primary_key: "subscription_id"
columns:
  - name: "subscription_id"
    type: "TEXT"
    description: "Unique subscription identifier"
  - name: "customer_id"
    type: "TEXT"
    description: "Foreign key to dim_customers.customer_id"
  - name: "plan_tier"
    type: "TEXT"
    description: "Starter, Growth, or Enterprise"
  - name: "mrr"
    type: "REAL"
    description: "Monthly Recurring Revenue in USD"
  - name: "status"
    type: "TEXT"
    description: "active, paused, or cancelled"
---

# Table: `fact_subscriptions`

Canonical recurring subscription fact table used for ARR and MRR reporting.
