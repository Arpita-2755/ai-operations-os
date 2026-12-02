"""Feature engineering store (WP-067, Data Science). Every builder takes an explicit `cutoff` and only uses rows
dated <= cutoff, so features are leak-free by construction (tested in tests/ml/test_features.py).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.data import TenantFrames

WEEK = "W-SUN"  # weeks end on Sunday (shop closed) -> Mon..Sun buckets


# ------------------------------------------------------------------------------------------ demand series
def weekly_demand(tf: TenantFrames) -> pd.DataFrame:
    """Weekly units per SKU (complete grid, zeros filled). Index: week_end; columns: SKUs.

    Note: recorded sales are censored by stockouts (lost sales are not observed) — a documented limitation.
    """
    s = tf.sales.assign(week=tf.sales.order_date.dt.to_period(WEEK).dt.end_time.dt.normalize())
    w = s.pivot_table(index="week", columns="sku", values="quantity", aggfunc="sum", fill_value=0.0)
    full = pd.date_range(w.index.min(), w.index.max(), freq=WEEK)
    w = w.reindex(full, fill_value=0.0)
    for sku in tf.products.sku:
        if sku not in w:
            w[sku] = 0.0
    # drop the first partial week and keep only complete weeks up to as_of
    complete = w.index <= tf.as_of.normalize() + pd.Timedelta(days=0)
    return w.loc[complete].iloc[1:]


def weekly_promo(tf: TenantFrames) -> pd.DataFrame:
    s = tf.sales.assign(week=tf.sales.order_date.dt.to_period(WEEK).dt.end_time.dt.normalize())
    p = s.pivot_table(index="week", columns="sku", values="promo", aggfunc="max", fill_value=False).astype(
        float
    )
    return p


def forecast_design(
    weekly: pd.DataFrame,
    promo: pd.DataFrame,
    products: pd.DataFrame,
    origins: list[pd.Timestamp],
    horizons: tuple[int, ...] = (1, 2, 3, 4),
    with_target: bool = True,
) -> pd.DataFrame:
    """Direct multi-horizon design matrix: one row per (SKU, origin, horizon). Features use data <= origin only,
    except `promo_planned` (promotions are business-planned and known in advance)."""
    cat = products.set_index("sku")["category"].astype("category")
    price = products.set_index("sku")["unit_price"]
    rows = []
    idx = weekly.index
    for origin in origins:
        pos = idx.get_loc(origin)
        hist = weekly.iloc[: pos + 1]
        lag = {k: hist.iloc[-k] for k in (1, 2, 3, 4)}
        roll4 = hist.iloc[-4:].mean()
        roll8 = hist.iloc[-8:].mean()
        roll13 = hist.iloc[-13:].mean()
        std8 = hist.iloc[-8:].std()
        zero13 = (hist.iloc[-13:] == 0).mean()
        last52 = hist.iloc[-52:]
        for h in horizons:
            target_week = origin + pd.Timedelta(weeks=h)
            yago_week = target_week - pd.Timedelta(weeks=52)
            yago = weekly.loc[yago_week] if yago_week in weekly.index and yago_week <= origin else roll13
            df = pd.DataFrame(
                {
                    "sku": weekly.columns,
                    "origin": origin,
                    "horizon": h,
                    "target_week": target_week,
                    "lag1": lag[1].to_numpy(),
                    "lag2": lag[2].to_numpy(),
                    "lag3": lag[3].to_numpy(),
                    "lag4": lag[4].to_numpy(),
                    "roll4": roll4.to_numpy(),
                    "roll8": roll8.to_numpy(),
                    "roll13": roll13.to_numpy(),
                    "std8": std8.fillna(0).to_numpy(),
                    "zero_share13": zero13.to_numpy(),
                    "mean52": last52.mean().to_numpy(),
                    "same_week_last_year": np.asarray(yago, dtype=float),
                    "week_of_year": target_week.isocalendar().week,
                    "month": target_week.month,
                    "promo_planned": (
                        promo.reindex(index=[target_week], columns=weekly.columns)
                        .fillna(0.0)
                        .iloc[0]
                        .to_numpy()
                    ),
                }
            )
            if with_target:
                df["y"] = weekly.loc[target_week].to_numpy() if target_week in weekly.index else np.nan
            rows.append(df)
    out = pd.concat(rows, ignore_index=True)
    out["category"] = pd.Categorical(out.sku.map(cat), categories=cat.cat.categories)
    out["log_price"] = np.log1p(out.sku.map(price).astype(float))
    return out


FORECAST_FEATURES = [
    "horizon",
    "lag1",
    "lag2",
    "lag3",
    "lag4",
    "roll4",
    "roll8",
    "roll13",
    "std8",
    "zero_share13",
    "mean52",
    "same_week_last_year",
    "week_of_year",
    "month",
    "promo_planned",
    "category",
    "log_price",
]


# ------------------------------------------------------------------------------------------- customers
def customer_features(tf: TenantFrames, cutoff: pd.Timestamp) -> pd.DataFrame:
    """RFM + trend + rhythm features at `cutoff` for customers with >= 1 order before cutoff."""
    s = tf.sales[tf.sales.order_date <= cutoff]
    orders = s.groupby(["customer_code", "order_no"]).agg(
        date=("order_date", "first"), value=("revenue", "sum")
    )
    orders = orders.reset_index().sort_values("date")
    g = orders.groupby("customer_code")
    feat = pd.DataFrame(
        {
            "last_order": g.date.max(),
            "first_order": g.date.min(),
            "orders_total": g.size(),
            "revenue_total": g.value.sum(),
        }
    )
    feat["recency_days"] = (cutoff - feat.last_order).dt.days
    feat["tenure_days"] = (cutoff - feat.first_order).dt.days
    for days in (90, 180, 365):
        w = orders[orders.date > cutoff - pd.Timedelta(days=days)].groupby("customer_code")
        feat[f"orders_{days}d"] = w.size().reindex(feat.index, fill_value=0)
        feat[f"revenue_{days}d"] = w.value.sum().reindex(feat.index, fill_value=0.0)
    prev90 = orders[
        (orders.date > cutoff - pd.Timedelta(days=180)) & (orders.date <= cutoff - pd.Timedelta(days=90))
    ]
    feat["revenue_prev90d"] = prev90.groupby("customer_code").value.sum().reindex(feat.index, fill_value=0.0)
    feat["revenue_trend"] = (feat.revenue_90d + 1) / (feat.revenue_prev90d + 1)
    feat["orders_trend"] = (feat.orders_90d + 0.5) / (
        prev90.groupby("customer_code").size().reindex(feat.index, fill_value=0) + 0.5
    )
    gaps = orders.groupby("customer_code").date.apply(lambda d: d.diff().dt.days.dropna())
    gstats = gaps.groupby(level=0).agg(["mean", "std", "count"])
    feat["mean_gap_days"] = gstats["mean"].reindex(feat.index)
    feat["std_gap_days"] = gstats["std"].reindex(feat.index)
    feat["mean_gap_days"] = feat.mean_gap_days.fillna(feat.tenure_days.clip(lower=30))
    feat["std_gap_days"] = feat.std_gap_days.fillna(feat.mean_gap_days)
    feat["recency_vs_gap"] = feat.recency_days / feat.mean_gap_days.clip(lower=1)
    breadth = s[s.order_date > cutoff - pd.Timedelta(days=180)].groupby("customer_code").sku.nunique()
    feat["sku_breadth_180d"] = breadth.reindex(feat.index, fill_value=0)
    feat["avg_order_value"] = feat.revenue_total / feat.orders_total
    cust = tf.customers.set_index("code")
    feat["segment"] = cust.segment.reindex(feat.index).astype("category")
    feat["region"] = cust.region.reindex(feat.index).astype("category")
    return feat.drop(columns=["last_order", "first_order"])


CUSTOMER_FEATURES = [
    "recency_days",
    "tenure_days",
    "orders_total",
    "revenue_total",
    "orders_90d",
    "revenue_90d",
    "orders_180d",
    "revenue_180d",
    "orders_365d",
    "revenue_365d",
    "revenue_trend",
    "orders_trend",
    "mean_gap_days",
    "std_gap_days",
    "recency_vs_gap",
    "sku_breadth_180d",
    "avg_order_value",
]


def churn_labels(tf: TenantFrames, cutoff: pd.Timestamp, window_days: int = 90) -> pd.Series:
    """Label = 1 if the customer places NO order in (cutoff, cutoff + window]. Requires the window inside the data."""
    end = cutoff + pd.Timedelta(days=window_days)
    if end > tf.as_of:
        raise ValueError("label window extends beyond available data")
    fut = tf.sales[(tf.sales.order_date > cutoff) & (tf.sales.order_date <= end)]
    active = set(fut.customer_code)
    past = set(tf.sales[tf.sales.order_date <= cutoff].customer_code)
    return pd.Series({c: int(c not in active) for c in past}, name="churn")


# -------------------------------------------------------------------------------------------- suppliers
GRACE_DAYS = 2


def po_features(tf: TenantFrames, pos: pd.DataFrame) -> pd.DataFrame:
    """Features for each PO using only POs *received before that PO's order date* (point-in-time history)."""
    hist = tf.purchase_orders.dropna(subset=["received_date"]).copy()
    hist["delay"] = (hist.received_date - hist.expected_date).dt.days
    hist["late"] = (hist.delay > GRACE_DAYS).astype(int)
    hist["lead"] = (hist.received_date - hist.order_date).dt.days
    sup = tf.suppliers.set_index("code")
    rows = []
    for sc, grp in pos.groupby("supplier_code"):
        h = hist[hist.supplier_code == sc].sort_values("received_date")
        rec_dates = h.received_date.to_numpy()
        for po in grp.itertuples(index=False):
            k = np.searchsorted(rec_dates, np.datetime64(po.order_date), side="left")
            past = h.iloc[:k]
            recent = past[past.received_date > po.order_date - pd.Timedelta(days=120)]
            n = len(past)
            late_rate = (past.late.sum() + 1) / (n + 4)  # Laplace-smoothed toward 25 %
            nominal = float(sup.nominal_lead_time_days.get(sc, np.nan))
            rows.append(
                {
                    "po_no": po.po_no,
                    "sku": po.sku,
                    "supplier_code": sc,
                    "hist_n": n,
                    "hist_late_rate": late_rate,
                    "recent_late_rate": (recent.late.sum() + 1) / (len(recent) + 4),
                    "hist_mean_delay": float(past.delay.mean()) if n else 0.0,
                    "hist_std_delay": float(past.delay.std()) if n > 1 else 0.0,
                    "hist_lead_ratio": float((past.lead / max(nominal, 1)).mean()) if n else 1.0,
                    "nominal_lead_days": nominal,
                    "tier": sup.reliability_tier.get(sc, "B"),
                    "order_month": po.order_date.month,
                    "monsoon": int(po.order_date.month in (7, 8)),
                    "open_pos_supplier": int(
                        (
                            (tf.purchase_orders.supplier_code == sc)
                            & (tf.purchase_orders.order_date < po.order_date)
                            & (
                                (tf.purchase_orders.received_date.isna())
                                | (tf.purchase_orders.received_date > po.order_date)
                            )
                        ).sum()
                    ),
                }
            )
    out = pd.DataFrame(rows)
    out["tier"] = pd.Categorical(out.tier, categories=["A", "B", "C"])
    return out


SUPPLIER_FEATURES = [
    "hist_n",
    "hist_late_rate",
    "recent_late_rate",
    "hist_mean_delay",
    "hist_std_delay",
    "hist_lead_ratio",
    "nominal_lead_days",
    "tier",
    "order_month",
    "monsoon",
    "open_pos_supplier",
]


def po_labels(pos: pd.DataFrame) -> pd.Series:
    delay = (pos.received_date - pos.expected_date).dt.days
    return (delay > GRACE_DAYS).astype(int)
