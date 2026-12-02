"""Production batch scoring (WP-024 explainability + prediction store, WP-021/22/23 serving).

python -m ml.score --tenant demo|second|all

For one tenant: load its data from Postgres (RLS session) -> train models on its own history -> write predictions
(each with confidence/interval, top factors, model version, data timestamp, supporting numbers) -> generate
prioritised Action Center items. Items a human already decided are never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import delete, select, text

from ml import anomaly, forecasting, inventory
from ml.classify import FittedModel, fit_and_compare
from ml.data import ROOT, TenantFrames, from_db
from ml.features import (
    CUSTOMER_FEATURES,
    FORECAST_FEATURES,
    GRACE_DAYS,
    SUPPLIER_FEATURES,
    churn_labels,
    customer_features,
    po_features,
    po_labels,
)

MIN_HISTORY_DAYS = 270


def _version(name: str, tf: TenantFrames) -> str:
    h = hashlib.sha256(f"{name}|{tf.as_of.date()}|{len(tf.sales)}".encode()).hexdigest()[:8]
    return f"{tf.as_of.date()}-{h}"


def _f(v: Any) -> Any:
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, pd.Timestamp):
        return str(v.date())
    if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
        return None
    return v


def clean_json(v: Any) -> Any:
    """Recursively make a value JSON-safe for Postgres JSONB (NaN/inf -> None, numpy -> python)."""
    if isinstance(v, dict):
        return {str(k): clean_json(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [clean_json(x) for x in v]
    v = _f(v)
    if isinstance(v, float) and not np.isfinite(v):
        return None
    return v


def _label(p: float, hi: float = 0.6, mid: float = 0.3) -> str:
    return "high" if p >= hi else "medium" if p >= mid else "low"


# --------------------------------------------------------------------------------------------- models
def score_forecast(tf: TenantFrames) -> tuple[list[dict[str, Any]], pd.DataFrame, str]:
    models, fc, _weekly = forecasting.fit_production(tf)
    version = _version("forecast", tf)
    contrib = models["point"].booster_.predict(fc[FORECAST_FEATURES], pred_contrib=True)[:, :-1]  # type: ignore[union-attr]
    rows = []
    for i, r in fc.reset_index(drop=True).iterrows():
        order = np.argsort(-np.abs(contrib[i]))[:4]
        factors = [
            {
                "feature": FORECAST_FEATURES[j],
                "value": _f(r[FORECAST_FEATURES[j]]),
                "contribution": round(float(contrib[i, j]), 4),
            }
            for j in order
        ]
        rows.append(
            {
                "kind": "forecast",
                "entity_type": "product",
                "entity_id": r.sku,
                "target_date": r.target_week.date(),
                "value": round(float(r.yhat), 3),
                "lower": round(float(r.lower), 3),
                "upper": round(float(r.upper), 3),
                "confidence": 0.8,
                "label": f"h{int(r.horizon)}",
                "factors": factors,
                "supporting": {
                    "horizon_weeks": int(r.horizon),
                    "last_week_units": _f(r.lag1),
                    "avg_4w": _f(r.roll4),
                    "avg_13w": _f(r.roll13),
                    "same_week_last_year": _f(r.same_week_last_year),
                    "interval": "80% conformalized quantile interval",
                },
                "model_name": "lightgbm_global_cqr",
                "model_version": version,
            }
        )
    h1 = fc[fc.horizon == 1][["sku", "yhat", "lower", "upper"]]
    return rows, h1, version


def score_inventory(
    tf: TenantFrames, h1: pd.DataFrame, fc_version: str
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    rt = inventory.risk_table(tf, tf.as_of, h1)
    rows = []
    for _, r in rt.iterrows():
        rows.append(
            {
                "kind": "stockout",
                "entity_type": "product",
                "entity_id": r.sku,
                "target_date": None,
                "value": float(r.stockout_risk),
                "lower": None,
                "upper": None,
                "confidence": None,
                "label": _label(r.stockout_risk, 0.5, 0.2),
                "factors": inventory.risk_factors(r),
                "supporting": {k: _f(v) for k, v in r.items()},
                "model_name": "stockout_risk_engine",
                "model_version": f"engine-v1+forecast-{fc_version}",
            }
        )
    return rows, rt


def _cutoffs(tf: TenantFrames) -> list[pd.Timestamp]:
    last_label_cut = tf.as_of - pd.Timedelta(days=90)
    return [last_label_cut - pd.DateOffset(months=3 * k) for k in range(4, -1, -1)]


def score_churn(tf: TenantFrames) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    span = (tf.as_of - tf.sales.order_date.min()).days
    if span < MIN_HISTORY_DAYS + 90:
        return [], {"skipped": "insufficient history for churn model"}
    cuts = _cutoffs(tf)
    sets = []
    for c in cuts:
        f = customer_features(tf, c)
        f = f[f.recency_days <= 180].join(churn_labels(tf, c, 90), how="inner")
        sets.append(f)
    train, val = pd.concat(sets[:-1]), sets[-1]
    feats = [*CUSTOMER_FEATURES, "segment", "region"]
    fitted, report = fit_and_compare(train, val, val, feats, ["segment", "region"], "churn")
    fm: FittedModel = fitted["lightgbm"]
    now = customer_features(tf, tf.as_of)
    now = now[now.recency_days <= 180]
    p = fm.proba(now)
    contrib = fm.contributions(now)
    version = _version("churn", tf)
    rows = []
    for (code, r), prob, fac in zip(now.iterrows(), p, contrib, strict=True):
        rows.append(
            {
                "kind": "churn",
                "entity_type": "customer",
                "entity_id": code,
                "target_date": None,
                "value": round(float(prob), 4),
                "lower": None,
                "upper": None,
                "confidence": None,
                "label": _label(prob, max(fm.threshold, 0.3), 0.15),
                "factors": fac,
                "supporting": {
                    k: _f(r[k])
                    for k in (
                        "recency_days",
                        "orders_90d",
                        "revenue_90d",
                        "revenue_prev90d",
                        "revenue_365d",
                        "mean_gap_days",
                        "revenue_trend",
                    )
                },
                "model_name": "churn_lightgbm_isotonic",
                "model_version": version,
            }
        )
    return rows, {"validation": report["lightgbm"]["validation"], "threshold": fm.threshold}


def score_suppliers(tf: TenantFrames) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    po = tf.purchase_orders
    rec = po[po.received_date.notna()]
    cut_val = tf.as_of - pd.Timedelta(days=150)
    train = rec[rec.order_date < cut_val]
    val = rec[(rec.order_date >= cut_val) & (rec.order_date < tf.as_of - pd.Timedelta(days=30))]
    version = _version("supplier", tf)
    rows: list[dict[str, Any]] = []
    info: dict[str, Any] = {}
    if len(train) > 200 and len(val) > 50:
        ft = (
            po_features(tf, train).set_index("po_no").join(po_labels(train.set_index("po_no")).rename("late"))
        )
        fv = po_features(tf, val).set_index("po_no").join(po_labels(val.set_index("po_no")).rename("late"))
        fitted, report = fit_and_compare(ft, fv, fv, SUPPLIER_FEATURES, ["tier"], "late")
        fm = fitted["logistic_regression"]
        info = {"validation": report["logistic_regression"]["validation"], "threshold": fm.threshold}
        open_po = po[po.received_date.isna()]
        if len(open_po):
            fo = po_features(tf, open_po).set_index("po_no")
            p = fm.proba(fo)
            contrib = fm.contributions(fo)
            meta = open_po.set_index("po_no")
            for (po_no, r), prob, fac in zip(fo.iterrows(), p, contrib, strict=True):
                m = meta.loc[po_no]
                overdue = int((tf.as_of - m.expected_date).days)
                rows.append(
                    {
                        "kind": "supplier_delay",
                        "entity_type": "purchase_order",
                        "entity_id": po_no,
                        "target_date": m.expected_date.date(),
                        "value": round(float(prob), 4),
                        "lower": None,
                        "upper": None,
                        "confidence": None,
                        "label": "overdue"
                        if overdue > GRACE_DAYS
                        else _label(prob, max(fm.threshold, 0.4), 0.25),
                        "factors": fac,
                        "supporting": {
                            "supplier_code": r.supplier_code,
                            "sku": r.sku,
                            "order_date": _f(m.order_date),
                            "expected_date": _f(m.expected_date),
                            "days_overdue": max(overdue, 0),
                            "quantity": _f(m.quantity),
                            "hist_late_rate": round(float(r.hist_late_rate), 3),
                        },
                        "model_name": "supplier_delay_logreg_isotonic",
                        "model_version": version,
                    }
                )
    # supplier reliability scores (deterministic statistics over the last 12 months)
    last = rec[rec.received_date > tf.as_of - pd.Timedelta(days=365)].copy()
    last["delay"] = (last.received_date - last.expected_date).dt.days
    last["late"] = last.delay > GRACE_DAYS
    last["lead"] = (last.received_date - last.order_date).dt.days
    for code, g in last.groupby("supplier_code"):
        late_rate = (g.late.sum() + 1) / (len(g) + 4)
        recent = g[g.received_date > tf.as_of - pd.Timedelta(days=180)]
        x = (recent.received_date - recent.received_date.min()).dt.days.to_numpy()
        slope = (
            float(np.polyfit(x, recent.lead.to_numpy(), 1)[0] * 30)
            if len(recent) > 5 and np.ptp(x) > 0
            else 0.0
        )
        score = float(np.clip(100 * (1 - late_rate) - 2 * max(g.delay.clip(lower=0).mean(), 0), 0, 100))
        rows.append(
            {
                "kind": "supplier_reliability",
                "entity_type": "supplier",
                "entity_id": code,
                "target_date": None,
                "value": round(score, 1),
                "lower": None,
                "upper": None,
                "confidence": None,
                "label": "reliable" if score >= 80 else "watch" if score >= 60 else "unreliable",
                "factors": [
                    {"feature": "late_rate_12m", "value": round(float(late_rate), 3)},
                    {"feature": "mean_delay_days", "value": round(float(g.delay.mean()), 2)},
                    {"feature": "lead_time_trend_days_per_month", "value": round(slope, 2)},
                ],
                "supporting": {
                    "pos_received_12m": len(g),
                    "mean_lead_days": round(float(g.lead.mean()), 1),
                    "lead_time_trend_days_per_month": round(slope, 2),
                },
                "model_name": "supplier_reliability_stats",
                "model_version": version,
            }
        )
    return rows, info


def score_anomalies(tf: TenantFrames) -> list[dict[str, Any]]:
    params = {"z_qty": anomaly.Z_QTY, "price_band": anomaly.PRICE_BAND, "contamination": 0.002}
    res_file = ROOT / "results/anomaly_evaluation.json"
    if res_file.exists():
        params.update(json.loads(res_file.read_text())["selected_parameters"])
    det = anomaly.detect_lines(tf.sales, params["contamination"], params["z_qty"], params["price_band"])
    recent = det[(det.order_date > tf.as_of - pd.Timedelta(days=60)) & det.flag_any]
    version = _version("anomaly", tf)
    rows = []
    for _, r in recent.iterrows():
        why, factors = anomaly.explain_line(r)
        rows.append(
            {
                "kind": "anomaly",
                "entity_type": "sales_line",
                "entity_id": f"{r.order_no}:{r.sku}",
                "target_date": r.order_date.date(),
                "value": round(float(max(r.qty_robust_z, r.iforest_score)), 3),
                "lower": None,
                "upper": None,
                "confidence": None,
                "label": "rule" if r.flag_rules else "iforest",
                "factors": factors,
                "supporting": {
                    "order_no": r.order_no,
                    "sku": r.sku,
                    "customer_code": r.customer_code,
                    "quantity": _f(r.quantity),
                    "unit_price": _f(r.unit_price),
                    "revenue": _f(r.revenue),
                    "typical_qty": round(float(r.typical_qty), 1),
                    "price_ratio": round(float(r.price_ratio), 3),
                    "why": why,
                    "parameters": params,
                },
                "model_name": "anomaly_rules_iforest",
                "model_version": version,
            }
        )
    return rows


# --------------------------------------------------------------------------------------------- actions
def build_actions(tf: TenantFrames, preds: list[dict[str, Any]], rt: pd.DataFrame) -> list[dict[str, Any]]:
    prod = tf.products.set_index("sku")
    cust = tf.customers.set_index("code")
    sup = tf.suppliers.set_index("code")
    acts: list[dict[str, Any]] = []
    for p in preds:
        s = p["supporting"]
        if p["kind"] == "stockout" and p["value"] >= inventory.ALERT_RISK:
            name = prod.loc[p["entity_id"], "name"]
            days = s["days_to_stockout"]
            acts.append(
                {
                    "kind": "stockout",
                    "entity_type": "product",
                    "entity_id": p["entity_id"],
                    "entity_label": f"{p['entity_id']} · {name}",
                    "title": f"{p['entity_id']} likely to stock out in ~{days:.0f} days ({p['value']:.0%} risk)",
                    "why": (
                        f"On hand {s['on_hand']:.0f} units plus {s['arriving_within_lead']:.0f} arriving vs forecast demand of "
                        f"{s['forecast_lead_time_demand']:.0f} units over the {s['lead_time_days']:.0f}-day effective lead time "
                        f"(supplier {s['supplier_code']} runs at {s['supplier_lead_ratio']}x its nominal lead time). "
                        f"Reorder point is {s['reorder_point']:.0f}."
                    ),
                    "expected_impact": f"About ₹{s['revenue_at_risk']:,.0f} of sales at risk before replenishment.",
                    "impact_value": s["revenue_at_risk"],
                    "recommendation": (
                        f"Raise a purchase order for {s['recommended_order_qty']:.0f} units with "
                        f"{s['supplier_code']} today (covers lead time + 4 weeks, rounded to MOQ)."
                        if s["recommended_order_qty"] > 0
                        else f"Enough stock is already on order but it lands in ~{s['days_to_next_arrival'] or '?'} "
                        f"days, after stock is expected to run out: ask {s['supplier_code']} to expedite the open PO "
                        "or arrange interim stock."
                    ),
                    "probability": p["value"],
                    "factors": p["factors"],
                    "model_version": p["model_version"],
                }
            )
        elif p["kind"] == "stockout" and s.get("excess_stock"):
            acts.append(
                {
                    "kind": "excess_stock",
                    "entity_type": "product",
                    "entity_id": p["entity_id"],
                    "entity_label": f"{p['entity_id']} · {prod.loc[p['entity_id'], 'name']}",
                    "title": f"{p['entity_id']} has {s['days_of_cover']:.0f} days of cover (excess stock)",
                    "why": (
                        f"On hand {s['on_hand']:.0f} units vs forecast {s['forecast_daily']:.2f} units/day; cover exceeds "
                        f"{inventory.EXCESS_COVER_DAYS} days."
                    ),
                    "expected_impact": f"About ₹{s['excess_value']:,.0f} of working capital tied up beyond 60 days of cover.",
                    "impact_value": s["excess_value"],
                    "recommendation": "Pause replenishment and consider a promotion or transfer for this SKU.",
                    "probability": 0.6,
                    "factors": p["factors"],
                    "model_version": p["model_version"],
                }
            )
        elif p["kind"] == "churn" and p["label"] == "high":
            name = cust.loc[p["entity_id"], "name"]
            top = ", ".join(f"{f['feature']}={f['value']}" for f in p["factors"][:3])
            impact = float(s.get("revenue_365d") or 0) * p["value"]
            acts.append(
                {
                    "kind": "churn",
                    "entity_type": "customer",
                    "entity_id": p["entity_id"],
                    "entity_label": f"{p['entity_id']} · {name}",
                    "title": f"{name} at risk of churning ({p['value']:.0%} in next 90 days)",
                    "why": (
                        f"Last order {s['recency_days']} days ago vs a usual gap of {s['mean_gap_days']:.0f} days; "
                        f"revenue last 90 days ₹{s['revenue_90d']:,.0f} vs ₹{s['revenue_prev90d']:,.0f} the 90 days before. "
                        f"Top model factors: {top}."
                    ),
                    "expected_impact": f"Expected annual revenue at risk ≈ ₹{impact:,.0f} (12-month revenue x probability).",
                    "impact_value": impact,
                    "recommendation": "Account manager to call this week; review open quotes and pricing; log the outcome.",
                    "probability": p["value"],
                    "factors": p["factors"],
                    "model_version": p["model_version"],
                }
            )
        elif p["kind"] == "supplier_delay" and (p["label"] in ("high", "overdue")):
            sc = s["supplier_code"]
            overdue = s["days_overdue"]
            qty, sku = s["quantity"], s["sku"]
            value = float(qty) * float(prod.loc[sku, "unit_cost"] or 0) if sku in prod.index else 0.0
            acts.append(
                {
                    "kind": "supplier_delay",
                    "entity_type": "purchase_order",
                    "entity_id": p["entity_id"],
                    "entity_label": f"{p['entity_id']} · {sup.loc[sc, 'name'] if sc in sup.index else sc}",
                    "title": (
                        f"{p['entity_id']} from {sc} is {overdue} days overdue"
                        if overdue > GRACE_DAYS
                        else f"{p['entity_id']} from {sc} likely to arrive late ({p['value']:.0%})"
                    ),
                    "why": (
                        f"Expected {s['expected_date']}; supplier's historical late rate {s['hist_late_rate']:.0%}. "
                        f"{qty:.0f} units of {sku} on this PO."
                    ),
                    "expected_impact": f"₹{value:,.0f} of inbound stock delayed; check dependent stockout alerts for {sku}.",
                    "impact_value": value,
                    "recommendation": "Call the supplier to confirm dispatch date; if not confirmed, source from an alternate supplier.",
                    "probability": 0.95 if overdue > GRACE_DAYS else p["value"],
                    "factors": p["factors"],
                    "model_version": p["model_version"],
                }
            )
        elif p["kind"] == "anomaly" and p["label"] == "rule":
            acts.append(
                {
                    "kind": "anomaly",
                    "entity_type": "sales_line",
                    "entity_id": p["entity_id"],
                    "entity_label": f"{s['order_no']} · {s['sku']}",
                    "title": f"Unusual sales line {s['order_no']} ({s['sku']})",
                    "why": s["why"],
                    "expected_impact": f"Line value ₹{s['revenue']:,.0f}; may distort revenue and forecasts if it is an entry error.",
                    "impact_value": float(s["revenue"] or 0),
                    "recommendation": "Verify the invoice entry with the sales team; correct and re-upload if it is a typo.",
                    "probability": 0.7,
                    "factors": p["factors"],
                    "model_version": p["model_version"],
                    "consequential": False,
                }
            )
    if acts:
        impacts = np.array([a["impact_value"] or 0 for a in acts], dtype=float)
        p90 = max(float(np.percentile(impacts, 90)), 1.0)
        for a in acts:
            a["priority"] = round(
                100 * a["probability"] * (0.5 + 0.5 * min(1.0, (a["impact_value"] or 0) / p90)), 1
            )
    return acts


# ----------------------------------------------------------------------------------------------- write
def write(
    tenant_id: uuid.UUID,
    tf: TenantFrames,
    preds: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    run_id: str,
) -> dict[str, int]:
    from app.db import tenant_session
    from app.models import ActionItem, Prediction

    ts = tf.as_of.to_pydatetime().replace(tzinfo=UTC)
    with tenant_session(tenant_id) as db:
        db.execute(
            delete(Prediction)
        )  # latest run replaces previous predictions (history kept in registry logs)
        db.add_all(
            [
                Prediction(
                    tenant_id=tenant_id,
                    data_timestamp=ts,
                    run_id=run_id,
                    **{k: clean_json(v) if k in ("factors", "supporting") else v for k, v in p.items()},
                )
                for p in preds
            ]
        )
        recent_decided = {
            (k, e)
            for k, e in db.execute(
                select(ActionItem.kind, ActionItem.entity_id).where(
                    ActionItem.status != "open",
                    ActionItem.decided_at > datetime.now(UTC) - timedelta(days=14),
                )
            )
        }
        db.execute(delete(ActionItem).where(ActionItem.status == "open"))
        n_new = 0
        for a in acts:
            if (a["kind"], a["entity_id"]) in recent_decided:
                continue
            db.add(
                ActionItem(
                    tenant_id=tenant_id,
                    kind=a["kind"],
                    entity_type=a["entity_type"],
                    entity_id=a["entity_id"],
                    entity_label=a["entity_label"][:200],
                    title=a["title"][:300],
                    why=a["why"],
                    factors=clean_json(a["factors"]),
                    expected_impact=a["expected_impact"],
                    impact_value=a["impact_value"],
                    recommendation=a["recommendation"],
                    priority=a["priority"],
                    confidence=a["probability"],
                    consequential=a.get("consequential", True),
                    model_version=a["model_version"],
                    data_timestamp=ts,
                )
            )
            n_new += 1
        db.execute(text("SELECT 1"))
    return {"predictions": len(preds), "actions": n_new}


def run_tenant(tenant_id: uuid.UUID) -> dict[str, Any]:
    t0 = time.time()
    tf = from_db(tenant_id)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    fc_rows, h1, fc_version = score_forecast(tf)
    inv_rows, rt = score_inventory(tf, h1, fc_version)
    churn_rows, churn_info = score_churn(tf)
    sup_rows, sup_info = score_suppliers(tf)
    an_rows = score_anomalies(tf)
    preds = fc_rows + inv_rows + churn_rows + sup_rows + an_rows
    acts = build_actions(tf, preds, rt)
    counts = write(tenant_id, tf, preds, acts, run_id)
    return {
        "tenant_id": str(tenant_id),
        "run_id": run_id,
        "as_of": str(tf.as_of.date()),
        **counts,
        "by_kind": pd.Series([p["kind"] for p in preds]).value_counts().to_dict(),
        "churn": churn_info,
        "supplier": sup_info,
        "seconds": round(time.time() - t0, 1),
    }


def main() -> None:
    import warnings

    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", category=FutureWarning)
    import sys

    sys.path.insert(0, str(ROOT / "apps/api"))
    from app.db import system_session

    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", default="all", help="tenant slug or 'all'")
    args = ap.parse_args()
    with system_session() as db:
        q = "SELECT id, slug FROM tenants" + ("" if args.tenant == "all" else " WHERE slug = :s")  # noqa: S608  # nosec B608 - constant fragment, slug bound
        tenants = db.execute(text(q), {"s": args.tenant}).all()
    log = []
    for tid, slug in tenants:
        res = run_tenant(tid)
        log.append({"slug": slug, **res})
        print(json.dumps({"slug": slug, **res}, default=str), flush=True)
    out = ROOT / "ml/registry/runs.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as fh:
        for r in log:
            fh.write(json.dumps(r, default=str) + "\n")


if __name__ == "__main__":
    main()
