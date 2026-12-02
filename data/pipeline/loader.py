"""Load cleaned entity frames into Postgres inside a tenant (RLS-enforced) session.

Postgres does not allow COPY FROM into tables with row-level security, so rows are inserted in batches with
`INSERT ... SELECT FROM unnest(arrays)` (one round trip per batch). Master data is upserted by natural key.
"""

from __future__ import annotations

import uuid
from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

BATCH = 5000


def _ids(db: Session, table: str, key: str) -> dict[str, uuid.UUID]:
    return {r[0]: r[1] for r in db.execute(text(f"SELECT {key}, id FROM {table}")).all()}  # noqa: S608  # nosec B608 - fixed table names


def known_codes(db: Session) -> dict[str, set[str]]:
    return {
        "suppliers": set(_ids(db, "suppliers", "code")),
        "products": set(_ids(db, "products", "sku")),
        "customers": set(_ids(db, "customers", "code")),
    }


def _none(v: Any) -> Any:
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT else v


def _arrays(df: pd.DataFrame, cols: list[str]) -> dict[str, list[Any]]:
    return {c: [_none(v) for v in df[c].tolist()] for c in cols}


def _exec_batches(db: Session, sql: str, df: pd.DataFrame, cols: list[str], extra: dict[str, Any]) -> int:
    n = 0
    for start in range(0, len(df), BATCH):
        part = df.iloc[start : start + BATCH]
        res = db.execute(text(sql), {**_arrays(part, cols), **extra})
        n += res.rowcount if res.rowcount is not None and res.rowcount >= 0 else len(part)
    return n


def load(
    db: Session, tenant_id: uuid.UUID, entity: str, df: pd.DataFrame, upload_id: uuid.UUID | None = None
) -> int:
    """Insert/upsert accepted rows for `entity`. Returns number of rows written."""
    if df.empty:
        return 0
    df = df.drop(columns=[c for c in df.columns if c.startswith("_")]).copy()
    t = {"tid": str(tenant_id)}
    if entity == "suppliers":
        sql = """INSERT INTO suppliers (id, tenant_id, code, name, country, reliability_tier, nominal_lead_time_days)
                 SELECT gen_random_uuid(), CAST(:tid AS uuid), u.* FROM unnest(
                   CAST(:code AS text[]), CAST(:name AS text[]), CAST(:country AS text[]),
                   CAST(:reliability_tier AS text[]), CAST(:nominal_lead_time_days AS float8[])) AS u
                 ON CONFLICT (tenant_id, code) DO UPDATE SET name=EXCLUDED.name, country=EXCLUDED.country,
                   reliability_tier=EXCLUDED.reliability_tier, nominal_lead_time_days=EXCLUDED.nominal_lead_time_days"""
        return _exec_batches(
            db, sql, df, ["code", "name", "country", "reliability_tier", "nominal_lead_time_days"], t
        )
    if entity == "customers":
        sql = """INSERT INTO customers (id, tenant_id, code, name, segment, region, since)
                 SELECT gen_random_uuid(), CAST(:tid AS uuid), u.* FROM unnest(
                   CAST(:code AS text[]), CAST(:name AS text[]), CAST(:segment AS text[]), CAST(:region AS text[]),
                   CAST(:since AS date[])) AS u
                 ON CONFLICT (tenant_id, code) DO UPDATE SET name=EXCLUDED.name, segment=EXCLUDED.segment,
                   region=EXCLUDED.region, since=EXCLUDED.since"""
        return _exec_batches(db, sql, df, ["code", "name", "segment", "region", "since"], t)
    if entity == "products":
        sup = _ids(db, "suppliers", "code")
        df["supplier_id"] = [str(sup[c]) if c in sup else None for c in df["supplier_code"]]
        sql = """INSERT INTO products (id, tenant_id, sku, name, category, unit, unit_price, unit_cost, supplier_id,
                   lead_time_days, min_order_qty)
                 SELECT gen_random_uuid(), CAST(:tid AS uuid), u.sku, u.name, u.category, COALESCE(u.unit, 'unit'),
                   u.unit_price, u.unit_cost, u.supplier_id, u.lead_time_days, u.min_order_qty FROM unnest(
                   CAST(:sku AS text[]), CAST(:name AS text[]), CAST(:category AS text[]), CAST(:unit AS text[]),
                   CAST(:unit_price AS float8[]), CAST(:unit_cost AS float8[]), CAST(:supplier_id AS uuid[]),
                   CAST(:lead_time_days AS float8[]), CAST(:min_order_qty AS float8[]))
                   AS u(sku, name, category, unit, unit_price, unit_cost, supplier_id, lead_time_days, min_order_qty)
                 ON CONFLICT (tenant_id, sku) DO UPDATE SET name=EXCLUDED.name, category=EXCLUDED.category,
                   unit=EXCLUDED.unit, unit_price=EXCLUDED.unit_price, unit_cost=EXCLUDED.unit_cost,
                   supplier_id=EXCLUDED.supplier_id, lead_time_days=EXCLUDED.lead_time_days,
                   min_order_qty=EXCLUDED.min_order_qty"""
        cols = [
            "sku",
            "name",
            "category",
            "unit",
            "unit_price",
            "unit_cost",
            "supplier_id",
            "lead_time_days",
            "min_order_qty",
        ]
        return _exec_batches(db, sql, df, cols, t)
    if entity == "sales":
        cust, prod = _ids(db, "customers", "code"), _ids(db, "products", "sku")
        df["customer_id"] = [str(cust[c]) for c in df["customer_code"]]
        df["product_id"] = [str(prod[c]) for c in df["sku"]]
        sql = """INSERT INTO sales (tenant_id, order_no, order_date, customer_id, product_id, quantity, unit_price,
                   revenue, promo, upload_id)
                 SELECT CAST(:tid AS uuid), u.*, CAST(:upload AS uuid) FROM unnest(
                   CAST(:order_no AS text[]), CAST(:order_date AS date[]), CAST(:customer_id AS uuid[]),
                   CAST(:product_id AS uuid[]), CAST(:quantity AS float8[]), CAST(:unit_price AS float8[]),
                   CAST(:revenue AS float8[]), CAST(:promo AS bool[]))
                   AS u(order_no, order_date, customer_id, product_id, quantity, unit_price, revenue, promo)
                 WHERE NOT EXISTS (  -- idempotent: an identical line already loaded is skipped
                   SELECT 1 FROM sales x WHERE x.order_no = u.order_no AND x.product_id = u.product_id
                     AND x.customer_id = u.customer_id AND x.order_date = u.order_date
                     AND x.quantity = u.quantity AND x.unit_price = u.unit_price)"""
        cols = [
            "order_no",
            "order_date",
            "customer_id",
            "product_id",
            "quantity",
            "unit_price",
            "revenue",
            "promo",
        ]
        return _exec_batches(db, sql, df, cols, {**t, "upload": str(upload_id) if upload_id else None})
    if entity == "inventory_snapshots":
        prod = _ids(db, "products", "sku")
        df["product_id"] = [str(prod[c]) for c in df["sku"]]
        df["on_order"] = df["on_order"].fillna(0.0)
        sql = """INSERT INTO inventory_snapshots (tenant_id, product_id, snapshot_date, on_hand, on_order)
                 SELECT CAST(:tid AS uuid), u.* FROM unnest(CAST(:product_id AS uuid[]),
                   CAST(:snapshot_date AS date[]), CAST(:on_hand AS float8[]), CAST(:on_order AS float8[])) AS u
                 ON CONFLICT (tenant_id, product_id, snapshot_date) DO UPDATE SET on_hand=EXCLUDED.on_hand,
                   on_order=EXCLUDED.on_order"""
        return _exec_batches(db, sql, df, ["product_id", "snapshot_date", "on_hand", "on_order"], t)
    if entity == "purchase_orders":
        sup, prod = _ids(db, "suppliers", "code"), _ids(db, "products", "sku")
        df["supplier_id"] = [str(sup[c]) for c in df["supplier_code"]]
        df["product_id"] = [str(prod[c]) for c in df["sku"]]
        df["status"] = [
            s if s else ("received" if r is not None and not pd.isna(r) else "open")
            for s, r in zip(df["status"].fillna(""), df["received_date"], strict=True)
        ]
        sql = """INSERT INTO purchase_orders (tenant_id, po_no, supplier_id, product_id, order_date, expected_date,
                   received_date, quantity, unit_cost, status)
                 SELECT CAST(:tid AS uuid), u.* FROM unnest(CAST(:po_no AS text[]), CAST(:supplier_id AS uuid[]),
                   CAST(:product_id AS uuid[]), CAST(:order_date AS date[]), CAST(:expected_date AS date[]),
                   CAST(:received_date AS date[]), CAST(:quantity AS float8[]), CAST(:unit_cost AS float8[]),
                   CAST(:status AS text[]))
                   AS u(po_no, supplier_id, product_id, order_date, expected_date, received_date, quantity, unit_cost,
                        status)
                 WHERE NOT EXISTS (SELECT 1 FROM purchase_orders x WHERE x.po_no = u.po_no
                                   AND x.product_id = u.product_id)"""
        cols = [
            "po_no",
            "supplier_id",
            "product_id",
            "order_date",
            "expected_date",
            "received_date",
            "quantity",
            "unit_cost",
            "status",
        ]
        return _exec_batches(db, sql, df, cols, t)
    raise ValueError(f"unknown entity {entity}")
