"""Read APIs over the explainable prediction store (Modules M3-M6, Outcomes O2/O6).

Every prediction returned carries: value/probability, interval or label, top contributing factors, supporting
numbers, model name + version and the data timestamp it was computed from.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.deps import require, tenant_db
from app.rbac import Perm

router = APIRouter(tags=["intelligence"])
RESULTS_DIR = Path(__file__).resolve().parents[2] / "results"
if not RESULTS_DIR.exists():  # repo layout (apps/api/app/routers -> repo root/results)
    RESULTS_DIR = Path(__file__).resolve().parents[4] / "results"


class PredictionOut(BaseModel):
    kind: str
    entity_type: str
    entity_id: str
    target_date: date | None
    value: float
    lower: float | None
    upper: float | None
    confidence: float | None
    label: str | None
    factors: list[Any] | None
    supporting: dict[str, Any] | None
    model_name: str
    model_version: str
    data_timestamp: datetime


_COLS = (
    "kind, entity_type, entity_id, target_date, value, lower, upper, confidence, label, factors, supporting, "
    "model_name, model_version, data_timestamp"
)


def _preds(
    db: Session, where: str, params: dict[str, Any], order: str = "value DESC", limit: int = 500
) -> list[PredictionOut]:
    rows = (
        db.execute(
            text(f"SELECT {_COLS} FROM predictions WHERE {where} ORDER BY {order} LIMIT :lim"),  # noqa: S608  # nosec B608 - where/order are server-side constants
            {**params, "lim": limit},
        )
        .mappings()
        .all()
    )
    return [PredictionOut(**r) for r in rows]


@lru_cache
def _result(name: str) -> dict[str, Any]:
    p = RESULTS_DIR / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


# ---------------------------------------------------------------------------------------------- forecasts
class ForecastSeries(BaseModel):
    sku: str
    name: str
    category: str | None
    history: list[dict[str, Any]]
    forecast: list[PredictionOut]


@router.get("/forecasts/summary", dependencies=[Depends(require(Perm.VIEW_FORECASTS))])
def forecast_summary(db: Session = Depends(tenant_db)) -> dict[str, Any]:
    r = db.execute(
        text("""SELECT count(DISTINCT entity_id), sum(value) FILTER (WHERE label='h1'),
                                  max(model_version), max(data_timestamp) FROM predictions WHERE kind='forecast'""")
    ).one()
    ev = _result("forecast_evaluation")
    return {
        "skus_forecast": r[0],
        "next_week_units_total": round(r[1] or 0, 1),
        "model_version": r[2],
        "data_timestamp": r[3],
        "evaluation": {
            k: ev.get(k)
            for k in (
                "protocol",
                "metrics",
                "best_baseline",
                "interval",
                "diebold_mariano",
                "lightgbm_vs_best_baseline_wape_improvement_pct",
            )
        }
        if ev
        else None,
        "evaluation_source": "results/forecast_evaluation.json (synthetic demo dataset)",
    }


@router.get("/forecasts/skus", dependencies=[Depends(require(Perm.VIEW_FORECASTS))])
def forecast_skus(
    db: Session = Depends(tenant_db), q: str = "", limit: int = Query(50, le=300)
) -> list[dict[str, Any]]:
    rows = db.execute(
        text("""
        SELECT p.sku, p.name, p.category, sum(f.value) AS next4w, max(f.model_version) AS v
        FROM products p LEFT JOIN predictions f ON f.kind='forecast' AND f.entity_id = p.sku
        WHERE (:q = '' OR p.sku ILIKE :like OR p.name ILIKE :like)
        GROUP BY p.sku, p.name, p.category ORDER BY next4w DESC NULLS LAST LIMIT :lim"""),
        {"q": q, "like": f"%{q}%", "lim": limit},
    ).all()
    return [
        {
            "sku": r[0],
            "name": r[1],
            "category": r[2],
            "next_4_weeks_units": round(r[3] or 0, 1),
            "model_version": r[4],
        }
        for r in rows
    ]


@router.get(
    "/forecasts/{sku}", response_model=ForecastSeries, dependencies=[Depends(require(Perm.VIEW_FORECASTS))]
)
def forecast_series(
    sku: str, weeks: int = Query(52, ge=8, le=104), db: Session = Depends(tenant_db)
) -> ForecastSeries:
    prod = db.execute(text("SELECT id, name, category FROM products WHERE sku = :s"), {"s": sku}).first()
    if prod is None:
        raise HTTPException(404, "Unknown SKU")
    hist = db.execute(
        text("""
        WITH b AS (SELECT max(order_date) AS mx FROM sales)
        SELECT (date_trunc('week', order_date) + interval '6 days')::date AS week_end, sum(quantity), sum(revenue)
        FROM sales, b WHERE product_id = :pid AND order_date > b.mx - :d
        AND (date_trunc('week', order_date) + interval '6 days')::date <= b.mx  -- complete weeks
        GROUP BY 1 ORDER BY 1"""),
        {"pid": prod[0], "d": weeks * 7},
    ).all()
    return ForecastSeries(
        sku=sku,
        name=prod[1],
        category=prod[2],
        history=[{"week_end": r[0], "units": round(r[1], 1), "revenue": round(r[2], 2)} for r in hist],
        forecast=_preds(db, "kind='forecast' AND entity_id=:s", {"s": sku}, order="target_date"),
    )


# ---------------------------------------------------------------------------------------------- inventory
@router.get(
    "/inventory/risk",
    response_model=list[PredictionOut],
    dependencies=[Depends(require(Perm.VIEW_INVENTORY))],
)
def inventory_risk(
    min_risk: float = Query(0.0, ge=0, le=1),
    excess_only: bool = False,
    limit: int = Query(200, le=500),
    db: Session = Depends(tenant_db),
) -> list[PredictionOut]:
    where = "kind='stockout' AND value >= :r" + (
        " AND (supporting->>'excess_stock')::boolean" if excess_only else ""
    )
    order = "(supporting->>'days_of_cover')::float DESC" if excess_only else "value DESC"
    return _preds(db, where, {"r": min_risk}, order=order, limit=limit)


@router.get("/inventory/{sku}", dependencies=[Depends(require(Perm.VIEW_INVENTORY))])
def inventory_detail(sku: str, db: Session = Depends(tenant_db)) -> dict[str, Any]:
    risk = _preds(db, "kind='stockout' AND entity_id=:s", {"s": sku}, limit=1)
    if not risk:
        raise HTTPException(404, "No inventory prediction for this SKU")
    snaps = db.execute(
        text("""SELECT i.snapshot_date, i.on_hand, i.on_order FROM inventory_snapshots i
                               JOIN products p ON p.id=i.product_id WHERE p.sku=:s ORDER BY 1 DESC LIMIT 26"""),
        {"s": sku},
    ).all()
    pos = db.execute(
        text("""SELECT po.po_no, po.order_date, po.expected_date, po.quantity, s.code
                             FROM purchase_orders po JOIN products p ON p.id=po.product_id
                             JOIN suppliers s ON s.id=po.supplier_id WHERE p.sku=:s AND po.status='open'
                             ORDER BY po.expected_date"""),
        {"s": sku},
    ).all()
    return {
        "risk": risk[0],
        "snapshots": [{"date": r[0], "on_hand": r[1], "on_order": r[2]} for r in reversed(snaps)],
        "open_purchase_orders": [
            {
                "po_no": r[0],
                "order_date": r[1],
                "expected_date": r[2],
                "quantity": r[3],
                "supplier_code": r[4],
            }
            for r in pos
        ],
    }


# ---------------------------------------------------------------------------------------------- customers
@router.get(
    "/customers/risk",
    response_model=list[PredictionOut],
    dependencies=[Depends(require(Perm.VIEW_CUSTOMERS))],
)
def customer_risk(
    min_prob: float = Query(0.0, ge=0, le=1),
    limit: int = Query(200, le=1000),
    db: Session = Depends(tenant_db),
) -> list[PredictionOut]:
    return _preds(db, "kind='churn' AND value >= :p", {"p": min_prob}, limit=limit)


@router.get("/customers/{code}", dependencies=[Depends(require(Perm.VIEW_CUSTOMERS))])
def customer_detail(code: str, db: Session = Depends(tenant_db)) -> dict[str, Any]:
    c = db.execute(
        text("SELECT id, code, name, segment, region, since FROM customers WHERE code=:c"), {"c": code}
    ).first()
    if c is None:
        raise HTTPException(404, "Unknown customer")
    monthly = db.execute(
        text("""SELECT date_trunc('month', order_date)::date, sum(revenue), count(DISTINCT order_no)
                                 FROM sales WHERE customer_id=:i GROUP BY 1 ORDER BY 1"""),
        {"i": c[0]},
    ).all()
    top = db.execute(
        text("""SELECT p.sku, p.name, sum(s.revenue) FROM sales s JOIN products p ON p.id=s.product_id
                             WHERE s.customer_id=:i GROUP BY 1,2 ORDER BY 3 DESC LIMIT 5"""),
        {"i": c[0]},
    ).all()
    churn = _preds(db, "kind='churn' AND entity_id=:c", {"c": code}, limit=1)
    return {
        "customer": {"code": c[1], "name": c[2], "segment": c[3], "region": c[4], "since": c[5]},
        "monthly": [{"month": r[0], "revenue": round(r[1], 2), "orders": r[2]} for r in monthly],
        "top_products": [{"sku": r[0], "name": r[1], "revenue": round(r[2], 2)} for r in top],
        "churn": churn[0] if churn else None,
    }


# ---------------------------------------------------------------------------------------------- suppliers
@router.get("/suppliers", dependencies=[Depends(require(Perm.VIEW_SUPPLIERS))])
def suppliers(db: Session = Depends(tenant_db)) -> list[dict[str, Any]]:
    rows = db.execute(
        text("""
        SELECT s.code, s.name, s.reliability_tier, s.nominal_lead_time_days, s.country,
               r.value, r.label, r.factors, r.supporting, r.model_version, r.data_timestamp,
               (SELECT count(*) FROM predictions d WHERE d.kind='supplier_delay' AND d.supporting->>'supplier_code'=s.code
                  AND d.label IN ('high','overdue')) AS at_risk_pos,
               (SELECT count(*) FROM purchase_orders po WHERE po.supplier_id=s.id AND po.status='open') AS open_pos
        FROM suppliers s LEFT JOIN predictions r ON r.kind='supplier_reliability' AND r.entity_id=s.code
        ORDER BY r.value ASC NULLS LAST""")
    ).all()
    keys = (
        "code",
        "name",
        "tier",
        "nominal_lead_time_days",
        "country",
        "reliability_score",
        "status",
        "factors",
        "supporting",
        "model_version",
        "data_timestamp",
        "at_risk_open_pos",
        "open_pos",
    )
    return [dict(zip(keys, r, strict=True)) for r in rows]


@router.get("/suppliers/{code}", dependencies=[Depends(require(Perm.VIEW_SUPPLIERS))])
def supplier_detail(code: str, db: Session = Depends(tenant_db)) -> dict[str, Any]:
    s = db.execute(
        text("SELECT id, code, name, reliability_tier, nominal_lead_time_days FROM suppliers WHERE code=:c"),
        {"c": code},
    ).first()
    if s is None:
        raise HTTPException(404, "Unknown supplier")
    lead = db.execute(
        text("""SELECT date_trunc('month', received_date)::date, avg(received_date - order_date),
                                     avg((received_date - expected_date > 2)::int), count(*)
                              FROM purchase_orders WHERE supplier_id=:i AND received_date IS NOT NULL
                              GROUP BY 1 ORDER BY 1"""),
        {"i": s[0]},
    ).all()
    return {
        "supplier": {"code": s[1], "name": s[2], "tier": s[3], "nominal_lead_time_days": s[4]},
        "lead_time_trend": [
            {
                "month": r[0],
                "avg_lead_days": round(float(r[1]), 1),
                "late_rate": round(float(r[2]), 3),
                "pos": r[3],
            }
            for r in lead
        ],
        "reliability": (
            _preds(db, "kind='supplier_reliability' AND entity_id=:c", {"c": code}, limit=1) or [None]
        )[0],
        "open_po_risk": _preds(db, "kind='supplier_delay' AND supporting->>'supplier_code'=:c", {"c": code}),
    }


# ---------------------------------------------------------------------------------------------- anomalies
@router.get(
    "/anomalies", response_model=list[PredictionOut], dependencies=[Depends(require(Perm.VIEW_ANOMALIES))]
)
def anomalies(db: Session = Depends(tenant_db)) -> list[PredictionOut]:
    return _preds(db, "kind='anomaly'", {}, order="target_date DESC, value DESC")


# ------------------------------------------------------------------------------------------------- models
@router.get("/models", dependencies=[Depends(require(Perm.VIEW_DASHBOARD))])
def models(db: Session = Depends(tenant_db)) -> dict[str, Any]:
    """Model registry view: versions in use for this tenant + measured offline evaluation (synthetic dataset)."""
    in_use = db.execute(
        text("""SELECT kind, model_name, max(model_version), max(data_timestamp), count(*)
                                FROM predictions GROUP BY kind, model_name ORDER BY kind""")
    ).all()
    names = (
        "forecast_evaluation",
        "inventory_risk_backtest",
        "churn_evaluation",
        "supplier_delay_evaluation",
        "anomaly_evaluation",
        "data_quality_eval",
    )
    return {
        "in_use": [
            {
                "kind": r[0],
                "model_name": r[1],
                "model_version": r[2],
                "data_timestamp": r[3],
                "predictions": r[4],
            }
            for r in in_use
        ],
        "evaluations": {n: _result(n) for n in names},
        "note": "Evaluation metrics were measured offline on the SYNTHETIC demo dataset by `python -m ml.evaluate`.",
    }
