"""Load a tenant's normalised tables into pandas — from the database (production batch jobs, RLS-enforced) or from the
generated CSVs (offline experiments). The CSV path applies the same exact-duplicate rule as the ingestion pipeline so
both sources yield identical frames.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class TenantFrames:
    products: pd.DataFrame
    customers: pd.DataFrame
    suppliers: pd.DataFrame
    sales: pd.DataFrame  # order_no, order_date, customer_code, sku, quantity, unit_price, revenue, promo
    inventory: pd.DataFrame  # sku, snapshot_date, on_hand, on_order
    purchase_orders: (
        pd.DataFrame
    )  # po_no, supplier_code, sku, order_date, expected_date, received_date, quantity
    as_of: pd.Timestamp
    source: str

    @property
    def data_timestamp(self) -> pd.Timestamp:
        return self.as_of


def _dates(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        df[c] = pd.to_datetime(df[c])
    return df


def from_csv(tenant: str = "demo", folder: Path | None = None) -> TenantFrames:
    d = folder or ROOT / "data/generated" / tenant
    sales = pd.read_csv(d / "sales.csv")
    sales = sales.drop_duplicates(
        subset=["order_no", "sku", "customer_code", "order_date", "quantity", "unit_price"], keep="first"
    )
    sales = _dates(sales, ["order_date"])
    inv = _dates(pd.read_csv(d / "inventory_snapshots.csv"), ["snapshot_date"])
    po = _dates(pd.read_csv(d / "purchase_orders.csv"), ["order_date", "expected_date", "received_date"])
    return TenantFrames(
        products=pd.read_csv(d / "products.csv"),
        customers=_dates(pd.read_csv(d / "customers.csv"), ["since"]),
        suppliers=pd.read_csv(d / "suppliers.csv"),
        sales=sales.reset_index(drop=True),
        inventory=inv,
        purchase_orders=po,
        as_of=sales.order_date.max(),
        source=f"csv:{d.relative_to(ROOT) if d.is_relative_to(ROOT) else d}",
    )


def from_db(tenant_id: uuid.UUID) -> TenantFrames:
    from app.db import tenant_session
    from sqlalchemy import text

    q = {
        "products": """SELECT p.sku, p.name, p.category, p.unit, p.unit_price, p.unit_cost, s.code AS supplier_code,
                       p.lead_time_days, p.min_order_qty FROM products p LEFT JOIN suppliers s ON s.id = p.supplier_id""",
        "customers": "SELECT code, name, segment, region, since FROM customers",
        "suppliers": "SELECT code, name, country, reliability_tier, nominal_lead_time_days FROM suppliers",
        "sales": """SELECT s.order_no, s.order_date, c.code AS customer_code, p.sku, s.quantity, s.unit_price,
                    s.revenue, s.promo FROM sales s JOIN customers c ON c.id = s.customer_id
                    JOIN products p ON p.id = s.product_id""",
        "inventory": """SELECT p.sku, i.snapshot_date, i.on_hand, i.on_order FROM inventory_snapshots i
                        JOIN products p ON p.id = i.product_id""",
        "purchase_orders": """SELECT po.po_no, s.code AS supplier_code, p.sku, po.order_date, po.expected_date,
                              po.received_date, po.quantity, po.unit_cost, po.status FROM purchase_orders po
                              JOIN suppliers s ON s.id = po.supplier_id JOIN products p ON p.id = po.product_id""",
    }
    frames: dict[str, pd.DataFrame] = {}
    with tenant_session(tenant_id) as db:
        conn = db.connection()
        for k, sql in q.items():
            frames[k] = pd.read_sql(text(sql), conn)
    sales = _dates(frames["sales"], ["order_date"])
    return TenantFrames(
        products=frames["products"],
        customers=_dates(frames["customers"], ["since"]),
        suppliers=frames["suppliers"],
        sales=sales,
        inventory=_dates(frames["inventory"], ["snapshot_date"]),
        purchase_orders=_dates(frames["purchase_orders"], ["order_date", "expected_date", "received_date"]),
        as_of=sales.order_date.max(),
        source=f"db:{tenant_id}",
    )
