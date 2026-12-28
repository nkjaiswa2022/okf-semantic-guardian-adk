---
okf_version: "0.3"
concept_id: "table.dim_customers"
concept_type: "table"
canonical_name: "dim_customers"
department: "Data Platform"
trust_tier: "certified"
owner: "data-platform@acme-example.internal"
freshness_sla_hours: 12
last_verified_at: "2026-12-26T00:00:00Z"
primary_key: "customer_id"
columns:
  - name: "customer_id"
    type: "TEXT"
    description: "Unique enterprise customer identifier"
  - name: "account_name"
    type: "TEXT"
    description: "Legal customer account name"
  - name: "segment"
    type: "TEXT"
    description: "Commercial segment (Enterprise, Mid-Market, SMB)"
  - name: "region"
    type: "TEXT"
    description: "Sales region (NA, EMEA, APAC)"
  - name: "last_login_date"
    type: "TEXT"
    description: "ISO date of most recent portal login"
  - name: "last_order_date"
    type: "TEXT"
    description: "ISO date of most recent completed order"
  - name: "is_churned"
    type: "INTEGER"
    description: "1 if customer has churned, 0 otherwise"
---

# Table: `dim_customers`

Canonical customer dimension table governed by the Data Platform team.
