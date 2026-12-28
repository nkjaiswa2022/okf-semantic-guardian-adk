---
okf_version: "0.3"
bundle_id: "acme-enterprise-semantic-layer"
title: "Acme Enterprise OKF Knowledge Index"
updated_at: "2026-12-28T00:00:00Z"
steward: "data-governance-board@acme-example.internal"
---

# Acme Enterprise OKF Knowledge Index

Progressive disclosure entry point. Agents MUST inspect this index before opening individual concept documents.

## Metrics

| Concept ID | Metric Name | Department | Trust Tier | Path |
| :--- | :--- | :--- | :--- | :--- |
| `metric.net_margin.finance` | Net Margin | Finance | `certified` | [metrics/net_margin_finance.md](metrics/net_margin_finance.md) |
| `metric.net_margin.marketing` | Net Margin | Marketing | `draft` | [metrics/net_margin_marketing.md](metrics/net_margin_marketing.md) |
| `metric.active_customer.finance` | Active Customer | Finance | `certified` | [metrics/active_customer_finance.md](metrics/active_customer_finance.md) |
| `metric.active_customer.marketing` | Active Customer | Marketing | `draft` | [metrics/active_customer_marketing.md](metrics/active_customer_marketing.md) |
| `metric.arr.finance` | Annual Recurring Revenue (ARR) | Finance | `certified` | [metrics/arr_finance.md](metrics/arr_finance.md) |

## Tables

| Concept ID | Table Name | Trust Tier | Path |
| :--- | :--- | :--- | :--- |
| `table.dim_customers` | `dim_customers` | `certified` | [tables/dim_customers.md](tables/dim_customers.md) |
| `table.fact_orders` | `fact_orders` | `certified` | [tables/fact_orders.md](tables/fact_orders.md) |
| `table.fact_subscriptions` | `fact_subscriptions` | `certified` | [tables/fact_subscriptions.md](tables/fact_subscriptions.md) |
