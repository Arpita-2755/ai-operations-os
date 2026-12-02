"""Operations dashboard analytics (Module M2 / Outcome O7). Numbers come from SQL over the tenant's own rows."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import require, tenant_db
from app.models import Customer, Product, Sale
from app.rbac import Perm

router = APIRouter(prefix="/analytics", tags=["analytics"])


class KpiSummary(BaseModel):
    as_of: date | None
    window_days: int
    revenue: float
    revenue_prev: float
    revenue_change_pct: float | None
    orders: int
    units: float
    active_customers: int
    products: int
    customers: int


def latest_sale_date(db: Session) -> date | None:
    return db.execute(select(func.max(Sale.order_date))).scalar()


@router.get("/kpis", response_model=KpiSummary, dependencies=[Depends(require(Perm.VIEW_DASHBOARD))])
def kpis(window_days: int = Query(30, ge=7, le=365), db: Session = Depends(tenant_db)) -> KpiSummary:
    """KPI cards for the latest `window_days` of data vs the preceding window (as-of = latest sale date)."""
    as_of = latest_sale_date(db)
    products = db.execute(select(func.count(Product.id))).scalar_one()
    customers = db.execute(select(func.count(Customer.id))).scalar_one()
    if as_of is None:
        return KpiSummary(
            as_of=None,
            window_days=window_days,
            revenue=0,
            revenue_prev=0,
            revenue_change_pct=None,
            orders=0,
            units=0,
            active_customers=0,
            products=products,
            customers=customers,
        )
    start = as_of - timedelta(days=window_days - 1)
    prev_start = start - timedelta(days=window_days)
    cur = db.execute(
        select(
            func.coalesce(func.sum(Sale.revenue), 0.0),
            func.count(func.distinct(Sale.order_no)),
            func.coalesce(func.sum(Sale.quantity), 0.0),
            func.count(func.distinct(Sale.customer_id)),
        ).where(Sale.order_date.between(start, as_of))
    ).one()
    prev = db.execute(
        select(func.coalesce(func.sum(Sale.revenue), 0.0)).where(
            Sale.order_date.between(prev_start, start - timedelta(days=1))
        )
    ).scalar_one()
    change = (float(cur[0]) - float(prev)) / float(prev) * 100 if prev else None
    return KpiSummary(
        as_of=as_of,
        window_days=window_days,
        revenue=round(float(cur[0]), 2),
        revenue_prev=round(float(prev), 2),
        revenue_change_pct=round(change, 2) if change is not None else None,
        orders=int(cur[1]),
        units=float(cur[2]),
        active_customers=int(cur[3]),
        products=products,
        customers=customers,
    )
