"""Seed the synthetic SQLite enterprise warehouse for OKF Semantic Guardian."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DDL_PATH = Path(__file__).parent / "warehouse_ddl.sql"
DEFAULT_DB_PATH = Path(__file__).parent / "enterprise_warehouse.sqlite"

CUSTOMERS = [
    ("CUST-001", "Northstar Logistics", "Enterprise", "NA", "2024-01-15", "2026-12-20", "2026-12-10", 0),
    ("CUST-002", "Helios BioLabs", "Enterprise", "EMEA", "2024-03-22", "2026-12-22", "2026-11-28", 0),
    ("CUST-003", "Pacific Freight Co", "Mid-Market", "APAC", "2024-06-10", "2026-12-25", "2026-10-15", 0),
    ("CUST-004", "Summit Retail Group", "Mid-Market", "NA", "2024-09-01", "2026-12-24", None, 0),
    ("CUST-005", "Redwood Apparel", "SMB", "NA", "2025-01-12", "2026-12-18", "2026-07-01", 0),
    ("CUST-006", "Aurora Cloud Works", "Enterprise", "EMEA", "2023-11-05", "2026-08-14", "2026-06-20", 1),
    ("CUST-007", "Kestrel Robotics", "Mid-Market", "APAC", "2025-04-19", "2026-12-26", "2026-12-19", 0),
    ("CUST-008", "Veridian Foods", "SMB", "EMEA", "2025-07-07", "2026-12-27", None, 0),
]

ORDERS = [
    ("ORD-1001", "CUST-001", "2026-12-10", "completed", 120000.0, 10000.0, 2000.0, 48000.0, 8000.0),
    ("ORD-1002", "CUST-002", "2026-11-28", "completed", 95000.0, 5000.0, 0.0, 38000.0, 6500.0),
    ("ORD-1003", "CUST-003", "2026-10-15", "completed", 45000.0, 2500.0, 1500.0, 20000.0, 4000.0),
    ("ORD-1004", "CUST-007", "2026-12-19", "completed", 62000.0, 2000.0, 0.0, 26000.0, 5000.0),
    ("ORD-1005", "CUST-005", "2026-07-01", "completed", 18000.0, 1000.0, 0.0, 9000.0, 2500.0),
    ("ORD-1006", "CUST-006", "2026-06-20", "refunded", 30000.0, 0.0, 30000.0, 12000.0, 3000.0),
    ("ORD-1007", "CUST-001", "2026-11-05", "cancelled", 15000.0, 0.0, 0.0, 6000.0, 1000.0),
]

SUBSCRIPTIONS = [
    ("SUB-501", "CUST-001", "Enterprise", 15000.0, "active", "2024-01-15", None),
    ("SUB-502", "CUST-002", "Enterprise", 12000.0, "active", "2024-03-22", None),
    ("SUB-503", "CUST-003", "Growth", 4500.0, "active", "2024-06-10", None),
    ("SUB-504", "CUST-007", "Growth", 5500.0, "active", "2025-04-19", None),
    ("SUB-505", "CUST-005", "Starter", 1200.0, "paused", "2025-01-12", None),
    ("SUB-506", "CUST-006", "Enterprise", 10000.0, "cancelled", "2023-11-05", "2026-09-01"),
]


def seed_warehouse(db_path: Path | str = DEFAULT_DB_PATH) -> Path:
    """Create and populate the synthetic SQLite warehouse deterministically."""
    target = Path(db_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    ddl_sql = DDL_PATH.read_text(encoding="utf-8")

    with sqlite3.connect(target) as conn:
        conn.executescript(ddl_sql)
        conn.executemany(
            """
            INSERT OR REPLACE INTO dim_customers (
                customer_id, account_name, segment, region,
                signup_date, last_login_date, last_order_date, is_churned
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            CUSTOMERS,
        )
        conn.executemany(
            """
            INSERT OR REPLACE INTO fact_orders (
                order_id, customer_id, order_date, order_status,
                gross_revenue, discount_amount, refund_amount, cogs, marketing_cac_allocated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ORDERS,
        )
        conn.executemany(
            """
            INSERT OR REPLACE INTO fact_subscriptions (
                subscription_id, customer_id, plan_tier, mrr,
                status, started_at, ended_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            SUBSCRIPTIONS,
        )
        conn.commit()
    return target


if __name__ == "__main__":
    out = seed_warehouse()
    print(f"Seeded synthetic warehouse at {out}")
