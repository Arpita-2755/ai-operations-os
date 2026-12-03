"""Operations dashboard analytics (Module M2 / Outcome O7). Numbers come from SQL over the tenant's own rows."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.deps import require, tenant_db
from app.models import Customer, Product, Sale
from app.rbac import Perm, has_perm
from app.security import Principal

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


class TrendPoint(BaseModel):
    week: date
    revenue: float
    units: float
    orders: int
    revenue_last_year: float | None


@router.get("/trend", response_model=list[TrendPoint], dependencies=[Depends(require(Perm.VIEW_SALES))])
def trend(weeks: int = Query(26, ge=4, le=104), db: Session = Depends(tenant_db)) -> list[TrendPoint]:
    """Weekly revenue/units/orders for the last `weeks` weeks with the same week one year earlier."""
    rows = db.execute(
        text("""
        WITH bounds AS (SELECT max(order_date) AS mx FROM sales),
        w AS (
          SELECT date_trunc('week', order_date)::date AS week, sum(revenue) AS revenue, sum(quantity) AS units,
                 count(DISTINCT order_no) AS orders
          FROM sales, bounds WHERE order_date > mx - (:weeks * 7 + 371) GROUP BY 1)
        SELECT a.week, a.revenue, a.units, a.orders, b.revenue AS revenue_ly
        FROM w a LEFT JOIN w b ON b.week = a.week - 364, bounds
        WHERE a.week > mx - :weeks * 7 - 7 AND a.week + 6 <= mx  -- complete weeks only
        ORDER BY a.week"""),
        {"weeks": weeks},
    ).all()
    return [
        TrendPoint(
            week=r[0],
            revenue=round(r[1], 2),
            units=round(r[2], 1),
            orders=r[3],
            revenue_last_year=round(r[4], 2) if r[4] is not None else None,
        )
        for r in rows
    ]


class Exceptions(BaseModel):
    stockout_high: int
    excess_stock: int
    churn_high: int
    supplier_late_or_overdue: int
    anomalies: int
    open_actions: int
    data_timestamp: str | None
    model_versions: dict[str, str]


@router.get("/exceptions", response_model=Exceptions)
def exceptions(
    principal: Principal = Depends(require(Perm.VIEW_DASHBOARD)), db: Session = Depends(tenant_db)
) -> Exceptions:
    """Exception counters for the dashboard (from the latest stored predictions and open actions)."""
    r = db.execute(
        text("""
        SELECT
          count(*) FILTER (WHERE kind='stockout' AND value >= 0.5),
          count(*) FILTER (WHERE kind='stockout' AND (supporting->>'excess_stock')::boolean),
          count(*) FILTER (WHERE kind='churn' AND label='high'),
          count(*) FILTER (WHERE kind='supplier_delay' AND label IN ('high','overdue')),
          count(*) FILTER (WHERE kind='anomaly'),
          max(data_timestamp)
        FROM predictions""")
    ).one()
    versions = dict(db.execute(text("SELECT kind, max(model_version) FROM predictions GROUP BY kind")).all())
    open_actions = db.execute(text("SELECT count(*) FROM action_items WHERE status='open'")).scalar_one()

    def allowed(perm: Perm, v: int) -> int:  # a role only sees counts for areas it may view (0 otherwise)
        return v if has_perm(principal.role, perm) else 0

    return Exceptions(
        stockout_high=allowed(Perm.VIEW_INVENTORY, r[0]),
        excess_stock=allowed(Perm.VIEW_INVENTORY, r[1]),
        churn_high=allowed(Perm.VIEW_CUSTOMERS, r[2]),
        supplier_late_or_overdue=allowed(Perm.VIEW_SUPPLIERS, r[3]),
        anomalies=r[4],
        open_actions=open_actions,
        data_timestamp=str(r[5].date()) if r[5] else None,
        model_versions=versions,
    )


class TopRow(BaseModel):
    key: str
    label: str
    revenue: float
    revenue_prev: float
    change_pct: float | None
    units: float


_DIMENSIONS = {
    "product": ("p.sku", "p.name"),
    "category": ("coalesce(p.category,'(none)')", "coalesce(p.category,'(none)')"),
    "customer": ("c.code", "c.name"),
    "region": ("coalesce(c.region,'(none)')", "coalesce(c.region,'(none)')"),
    "segment": ("coalesce(c.segment,'(none)')", "coalesce(c.segment,'(none)')"),
}


@router.get("/top", response_model=list[TopRow], dependencies=[Depends(require(Perm.VIEW_SALES))])
def top(
    dimension: str = Query("product", pattern="^(product|category|customer|region|segment)$"),
    window_days: int = Query(90, ge=7, le=365),
    limit: int = Query(10, ge=1, le=100),
    order: str = Query("revenue", pattern="^(revenue|decline)$"),
    db: Session = Depends(tenant_db),
) -> list[TopRow]:
    """Drill-down: revenue by dimension for the window vs the previous window ('decline' = biggest drops)."""
    key, label = _DIMENSIONS[dimension]  # whitelisted SQL fragments only
    order_sql = "revenue DESC" if order == "revenue" else "(coalesce(revenue, 0) - revenue_prev) ASC"
    rows = db.execute(
        text(f"""
        WITH b AS (SELECT max(order_date) AS mx FROM sales), agg AS (
        SELECT {key} AS k, max({label}) AS l,
          sum(s.revenue) FILTER (WHERE s.order_date > b.mx - :w) AS revenue,
          coalesce(sum(s.revenue) FILTER (WHERE s.order_date <= b.mx - :w AND s.order_date > b.mx - 2 * :w), 0)
            AS revenue_prev,
          coalesce(sum(s.quantity) FILTER (WHERE s.order_date > b.mx - :w), 0) AS units
        FROM sales s JOIN products p ON p.id = s.product_id JOIN customers c ON c.id = s.customer_id, b
        WHERE s.order_date > b.mx - 2 * :w
        GROUP BY 1 HAVING sum(s.revenue) FILTER (WHERE s.order_date > b.mx - :w) IS NOT NULL
           OR :ord = 'decline')
        SELECT * FROM agg ORDER BY {order_sql} NULLS LAST LIMIT :lim"""),  # noqa: S608  # nosec B608 - fragments from fixed whitelist
        {"w": window_days, "lim": limit, "ord": order},
    ).all()
    out = []
    for k, lab, rev, prev, units in rows:
        rev = float(rev or 0)
        out.append(
            TopRow(
                key=str(k),
                label=str(lab),
                revenue=round(rev, 2),
                revenue_prev=round(float(prev), 2),
                change_pct=round((rev - prev) / prev * 100, 1) if prev else None,
                units=round(float(units), 1),
            )
        )
    return out
