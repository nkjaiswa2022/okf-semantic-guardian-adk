# Enterprise Departmental KPI Policy Documents (Synthetic)

## 1. Finance Department Policy (CFO Office — Q4 Governance Charter)
- **Owner**: `finance-data-steward@acme-example.internal`
- **Trust Tier**: `certified`
- **Net Margin**:
  - Definition: `(SUM(gross_revenue - discount_amount - refund_amount) - SUM(cogs)) / NULLIF(SUM(gross_revenue - discount_amount - refund_amount), 0)`
  - Filter: Only `order_status = 'completed'` orders. Excludes marketing CAC (tracked separately under OpEx).
- **Active Customer**:
  - Definition: A customer who has at least one `completed` order in `fact_orders` within the last 90 days AND `is_churned = 0`.
  - Filter: Excludes trial-only logins without revenue.
- **Annual Recurring Revenue (ARR)**:
  - Definition: `SUM(mrr) * 12` for subscriptions where `status = 'active'`.

## 2. Marketing Department Policy (Growth Analytics Wiki — Uncertified Draft)
- **Owner**: `growth-analytics@acme-example.internal`
- **Trust Tier**: `draft`
- **Net Margin**:
  - Definition: `(SUM(gross_revenue) - SUM(cogs) - SUM(marketing_cac_allocated)) / NULLIF(SUM(gross_revenue), 0)`
  - Conflict Note: Includes `marketing_cac_allocated` in margin denominator/numerator and omits `discount_amount` and `refund_amount` deductions.
- **Active Customer**:
  - Definition: Any customer in `dim_customers` with `last_login_date >= date('now', '-30 days')`, regardless of whether they placed an order.
  - Conflict Note: Uses 30-day login activity instead of 90-day completed purchase activity.
