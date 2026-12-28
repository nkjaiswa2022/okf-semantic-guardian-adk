-- Synthetic Enterprise Warehouse DDL (BigQuery-compatible / SQLite-executable)
-- Represents core commercial & finance tables for Acme Retail Corp.

CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id TEXT PRIMARY KEY,
    account_name TEXT NOT NULL,
    segment TEXT NOT NULL,           -- 'Enterprise', 'Mid-Market', 'SMB'
    region TEXT NOT NULL,            -- 'NA', 'EMEA', 'APAC'
    signup_date TEXT NOT NULL,       -- YYYY-MM-DD
    last_login_date TEXT NOT NULL,   -- YYYY-MM-DD
    last_order_date TEXT,            -- YYYY-MM-DD (nullable for non-purchasers)
    is_churned INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    order_date TEXT NOT NULL,        -- YYYY-MM-DD
    order_status TEXT NOT NULL,      -- 'completed', 'refunded', 'cancelled'
    gross_revenue REAL NOT NULL,
    discount_amount REAL NOT NULL DEFAULT 0.0,
    refund_amount REAL NOT NULL DEFAULT 0.0,
    cogs REAL NOT NULL,
    marketing_cac_allocated REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (customer_id) REFERENCES dim_customers(customer_id)
);

CREATE TABLE IF NOT EXISTS fact_subscriptions (
    subscription_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    plan_tier TEXT NOT NULL,         -- 'Starter', 'Growth', 'Enterprise'
    mrr REAL NOT NULL,
    status TEXT NOT NULL,            -- 'active', 'paused', 'cancelled'
    started_at TEXT NOT NULL,
    ended_at TEXT,
    FOREIGN KEY (customer_id) REFERENCES dim_customers(customer_id)
);
