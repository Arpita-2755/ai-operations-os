"""KPI SQL views (WP-066, Data Science). Definitions: docs/data/KPI_DEFINITIONS.md.

Views are created WITH (security_invoker = true): they run with the caller's privileges, so the row-level-security
policies of the underlying tables still apply (a default view would run as its owner, who bypasses RLS).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

VIEWS = {
    "v_daily_sales": """
        SELECT tenant_id, order_date AS day, sum(revenue) AS revenue, sum(quantity) AS units,
               count(DISTINCT order_no) AS orders, count(DISTINCT customer_id) AS active_customers
        FROM sales GROUP BY tenant_id, order_date""",
    "v_weekly_sales": """
        SELECT tenant_id, date_trunc('week', order_date)::date AS week_start, sum(revenue) AS revenue,
               sum(quantity) AS units, count(DISTINCT order_no) AS orders,
               sum(revenue) / NULLIF(count(DISTINCT order_no), 0) AS avg_order_value
        FROM sales GROUP BY tenant_id, date_trunc('week', order_date)""",
    "v_product_kpis": """
        SELECT s.tenant_id, p.id AS product_id, p.sku, p.category,
               sum(s.revenue) AS revenue_total, sum(s.quantity) AS units_total,
               sum(s.revenue) - sum(s.quantity * coalesce(p.unit_cost, 0)) AS gross_margin,
               max(s.order_date) AS last_sold
        FROM sales s JOIN products p ON p.id = s.product_id GROUP BY s.tenant_id, p.id, p.sku, p.category""",
    "v_customer_rfm": """
        SELECT s.tenant_id, c.id AS customer_id, c.code, c.segment, c.region,
               (SELECT max(order_date) FROM sales) - max(s.order_date) AS recency_days,
               count(DISTINCT s.order_no) AS frequency, sum(s.revenue) AS monetary
        FROM sales s JOIN customers c ON c.id = s.customer_id
        GROUP BY s.tenant_id, c.id, c.code, c.segment, c.region""",
    "v_supplier_performance": """
        SELECT po.tenant_id, sp.id AS supplier_id, sp.code,
               count(*) FILTER (WHERE po.received_date IS NOT NULL) AS pos_received,
               avg(po.received_date - po.order_date) FILTER (WHERE po.received_date IS NOT NULL) AS avg_lead_days,
               avg((po.received_date - po.expected_date > 2)::int) FILTER (WHERE po.received_date IS NOT NULL)
                   AS late_rate,
               count(*) FILTER (WHERE po.status = 'open') AS open_pos
        FROM purchase_orders po JOIN suppliers sp ON sp.id = po.supplier_id
        GROUP BY po.tenant_id, sp.id, sp.code""",
    "v_inventory_latest": """
        SELECT DISTINCT ON (i.tenant_id, i.product_id) i.tenant_id, i.product_id, p.sku, i.snapshot_date,
               i.on_hand, i.on_order, i.on_hand * coalesce(p.unit_cost, 0) AS stock_value
        FROM inventory_snapshots i JOIN products p ON p.id = i.product_id
        ORDER BY i.tenant_id, i.product_id, i.snapshot_date DESC""",
}


def upgrade() -> None:
    for name, sql in VIEWS.items():
        op.execute(f"CREATE OR REPLACE VIEW {name} WITH (security_invoker = true) AS {sql}")
        op.execute(f"GRANT SELECT ON {name} TO aiops_app")


def downgrade() -> None:
    for name in VIEWS:
        op.execute(f"DROP VIEW IF EXISTS {name}")
