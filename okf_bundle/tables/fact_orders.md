---
okf_version: "0.3"
concept_id: "table.fact_orders"
concept_type: "table"
canonical_name: "fact_orders"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-26T00:00:00Z"
primary_key: "order_id"
columns:
  - name: "order_id"
    type: "TEXT"
    description: "Unique order identifier"
  - name: "customer_id"
    type: "TEXT"
    description: "Foreign key to dim_customers.customer_id"
  - name: "order_date"
    type: "TEXT"
    description: "ISO date when order was booked"
  - name: "order_status"
    type: "TEXT"
    description: "completed, refunded, or cancelled"
  - name: "gross_revenue"
    type: "REAL"
    description: "Gross booked order amount in USD"
  - name: "discount_amount"
    type: "REAL"
    description: "Contractual discounts applied in USD"
  - name: "refund_amount"
    type: "REAL"
    description: "Refunded amount in USD"
  - name: "cogs"
    type: "REAL"
    description: "Direct cost of goods sold in USD"
  - name: "marketing_cac_allocated"
    type: "REAL"
    description: "Allocated marketing acquisition cost (OpEx, excluded from Finance Net Margin)"
---

# Table: `fact_orders`

Canonical transactional order fact table. Always filter `order_status = 'completed'` for recognized revenue and margin metrics.
