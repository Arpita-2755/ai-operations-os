"""Inventory intelligence: reorder point, safety stock, probabilistic stockout risk, excess stock (WP-021, AI/ML).

Formulas (daily units; L = effective lead time in days; z = service-level quantile, 95 % -> 1.645):
    mu_d          = forecast weekly demand / 7
    sigma_d       = sigma_week / sqrt(7),  sigma_week = (upper80 - lower80) / (2 * 1.2816)
    safety stock  = z * sigma_d * sqrt(L)
    reorder point = mu_d * L + safety stock
    risk          = 1 - (1 - P(D_a > on_hand)) * (1 - P(D_H > on_hand + arrivals by H))
                    a = estimated days until the first open PO arrives (expected date stretched by the supplier's
                        actual/nominal lead-time ratio); H = horizon (lead time). D_t ~ Normal(mu_d t, sigma_d sqrt t).
                    i.e. stock can run out before the next delivery lands even if the delivery would cover demand.
    days of cover = on_hand / mu_d
Effective lead time L = nominal lead time x the supplier's historical (actual / nominal) lead-time ratio.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ml.data import TenantFrames

Z_95 = 1.645
EXCESS_COVER_DAYS = 120
ALERT_RISK = 0.5


def expected_shortfall(mu: float, sigma: float, stock: float) -> float:
    """E[max(D - S, 0)] for D ~ Normal(mu, sigma): expected units short (standard loss function)."""
    sigma = max(sigma, 1e-6)
    k = (stock - mu) / sigma
    return float(max((mu - stock) * (1 - stats.norm.cdf(k)) + sigma * stats.norm.pdf(k), 0.0))


def supplier_lead_ratio(tf: TenantFrames, asof: pd.Timestamp) -> pd.Series:
    po = tf.purchase_orders
    rec = po[(po.received_date.notna()) & (po.received_date <= asof)]
    rec = rec[rec.received_date > asof - pd.Timedelta(days=270)]
    nominal = tf.suppliers.set_index("code").nominal_lead_time_days
    ratio = ((rec.received_date - rec.order_date).dt.days / rec.supplier_code.map(nominal)).groupby(
        rec.supplier_code
    )
    return ratio.mean().clip(0.8, 3.0)


def risk_table(
    tf: TenantFrames, asof: pd.Timestamp, weekly_fc: pd.DataFrame, horizon_days: int | None = None
) -> pd.DataFrame:
    """weekly_fc: columns sku, yhat, lower, upper for the next week (h=1) at `asof`."""
    prod = tf.products.set_index("sku")
    inv = tf.inventory[tf.inventory.snapshot_date <= asof].sort_values("snapshot_date").groupby("sku").last()
    po = tf.purchase_orders
    open_po = po[(po.order_date <= asof) & ((po.received_date.isna()) | (po.received_date > asof))]
    ratio = supplier_lead_ratio(tf, asof)
    fc = weekly_fc.set_index("sku")
    out = []
    for sku, p in prod.iterrows():
        mu_w = float(fc.yhat.get(sku, 0.0))
        sigma_w = max(float((fc.upper.get(sku, mu_w) - fc.lower.get(sku, mu_w)) / (2 * 1.2816)), 1e-6)
        mu_d, sigma_d = max(mu_w / 7, 1e-6), sigma_w / np.sqrt(7)
        lr = float(ratio.get(p.supplier_code, 1.0)) if isinstance(p.supplier_code, str) else 1.0
        L = float(p.lead_time_days or 7) * lr
        H = horizon_days or L
        on_hand = float(inv.on_hand.get(sku, 0.0))
        sku_po = open_po[open_po.sku == sku]
        # estimated arrival = order date + promised lead x supplier's actual/nominal ratio (late suppliers arrive later)
        est_arrival = sku_po.order_date + (sku_po.expected_date - sku_po.order_date) * lr
        days_to = np.maximum((est_arrival - asof).dt.days.to_numpy(), 1)
        arriving = float(sku_po.quantity[days_to <= H].sum())
        on_order = float(sku_po.quantity.sum())
        first = float(days_to.min()) if len(days_to) else float("inf")
        mean_H, sd_H = mu_d * H, sigma_d * np.sqrt(H)
        a = min(first, H)
        p_before = float(1 - stats.norm.cdf(on_hand, loc=mu_d * a, scale=max(sigma_d * np.sqrt(a), 1e-6)))
        p_after = float(1 - stats.norm.cdf(on_hand + arriving, loc=mean_H, scale=max(sd_H, 1e-6)))
        risk = 1 - (1 - p_before) * (1 - p_after)
        short = max(
            expected_shortfall(mu_d * a, sigma_d * np.sqrt(a), on_hand),
            expected_shortfall(mean_H, sd_H, on_hand + arriving),
        )
        ss = Z_95 * sigma_d * np.sqrt(L)
        rop = mu_d * L + ss
        cover = on_hand / mu_d
        moq = float(p.min_order_qty or 1)
        rec_qty = max(rop + mu_d * 28 - (on_hand + on_order), 0.0)
        rec_qty = float(np.ceil(rec_qty / moq) * moq) if rec_qty > 0 else 0.0
        excess = cover > EXCESS_COVER_DAYS and mu_d > 0.05
        out.append(
            {
                "sku": sku,
                "name": p["name"],
                "category": p.category,
                "supplier_code": p.supplier_code,
                "on_hand": round(on_hand, 1),
                "on_order": round(on_order, 1),
                "arriving_within_lead": round(arriving, 1),
                "forecast_daily": round(mu_d, 3),
                "forecast_lead_time_demand": round(mean_H, 1),
                "days_to_next_arrival": round(first, 1) if np.isfinite(first) else None,
                "sigma_daily": round(sigma_d, 3),
                "lead_time_days": round(L, 1),
                "supplier_lead_ratio": round(lr, 2),
                "safety_stock": round(ss, 1),
                "reorder_point": round(rop, 1),
                "days_of_cover": round(min(cover, 999), 1),
                "days_to_stockout": round(min(cover, 999), 1),
                "stockout_risk": round(risk, 4),
                "recommended_order_qty": rec_qty,
                "excess_stock": bool(excess),
                "excess_value": round(max(on_hand - mu_d * 60, 0) * float(p.unit_cost or 0), 2)
                if excess
                else 0.0,
                "expected_units_short": round(short, 1),
                "revenue_at_risk": round(short * float(p.unit_price or 0), 2),
            }
        )
    return pd.DataFrame(out)


def risk_factors(r: pd.Series) -> list[dict[str, object]]:
    return [
        {"feature": "on_hand", "value": r.on_hand, "effect": "lower stock raises risk"},
        {
            "feature": "forecast_lead_time_demand",
            "value": r.forecast_lead_time_demand,
            "effect": "expected demand before replenishment can arrive",
        },
        {
            "feature": "lead_time_days",
            "value": r.lead_time_days,
            "effect": f"supplier actual/nominal lead-time ratio {r.supplier_lead_ratio}",
        },
        {
            "feature": "arriving_within_lead",
            "value": r.arriving_within_lead,
            "effect": "open POs due in time",
        },
        {
            "feature": "days_to_next_arrival",
            "value": r.days_to_next_arrival,
            "effect": "stock must last until the next delivery lands",
        },
        {"feature": "sigma_daily", "value": r.sigma_daily, "effect": "forecast uncertainty"},
    ]


def backtest(
    tf: TenantFrames, labels_stockouts: pd.DataFrame, forecaster, weeks: int = 20, window_days: int = 14
):
    """Weekly as-of dates over the last `weeks` weeks; label = any labelled stockout day for the SKU in
    (asof, asof + window_days]. `forecaster(asof)` returns next-week forecasts made with data <= asof only."""
    so = labels_stockouts.assign(date=pd.to_datetime(labels_stockouts.date))
    end = tf.as_of - pd.Timedelta(days=window_days)
    # Mondays = inventory snapshot days (no stale stock levels)
    dates = list(pd.date_range(end - pd.Timedelta(weeks=weeks), end, freq="W-MON"))
    rows = []
    for d in dates:
        fc = forecaster(d)
        rt = risk_table(tf, d, fc, horizon_days=window_days)
        fut = so[(so.date > d) & (so.date <= d + pd.Timedelta(days=window_days))]
        hit = set(fut.sku)
        rt["label"] = rt.sku.isin(hit).astype(int)
        rt["asof"] = d
        rows.append(rt)
    return pd.concat(rows, ignore_index=True)
