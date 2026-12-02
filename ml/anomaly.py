"""Anomaly detection: statistical (robust z, STL residuals) and ML (Isolation Forest) (WP-070, Data Science).

Line-level detectors (each sales line):
  - qty_robust_z  = (log1p(qty) - median_sku) / (1.4826 * MAD_sku)          -> flag if > 4
  - price_ratio   = unit_price / median unit_price of the SKU in that month   -> flag if outside [1/1.6, 1.6]
  - Isolation Forest on [qty_robust_z, log price ratio, log revenue ratio, log1p(qty)]
Series-level detector: STL (period 7) on daily SKU revenue; residual robust z > 4.5 flags an SKU-day.
Limitation (stated in the report): injected anomalies are cleaner than real ones, so scores are optimistic.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from statsmodels.tsa.seasonal import STL

SEED = 42
Z_QTY = 4.0
PRICE_BAND = 1.6
Z_STL = 4.5


def line_features(sales: pd.DataFrame) -> pd.DataFrame:
    s = sales.copy()
    s["log_qty"] = np.log1p(s.quantity)
    g = s.groupby("sku").log_qty
    med = g.transform("median")
    mad = g.transform(lambda x: np.median(np.abs(x - np.median(x)))).replace(0, np.nan)
    s["qty_robust_z"] = ((s.log_qty - med) / (1.4826 * mad)).fillna(0.0)
    month = s.order_date.dt.to_period("M")
    s["price_ratio"] = s.unit_price / s.groupby([s.sku, month]).unit_price.transform("median")
    s["log_price_ratio"] = np.log(s.price_ratio.clip(1e-6))
    s["log_rev_ratio"] = np.log((s.revenue + 1) / (s.groupby("sku").revenue.transform("median") + 1))
    s["typical_qty"] = np.expm1(med)
    return s


def detect_lines(
    sales: pd.DataFrame, contamination: float = 0.002, z_qty: float = Z_QTY, price_band: float = PRICE_BAND
) -> pd.DataFrame:
    s = line_features(sales)
    s["flag_qty"] = s.qty_robust_z > z_qty
    s["flag_price"] = (s.price_ratio > price_band) | (s.price_ratio < 1 / price_band)
    s["flag_rules"] = s.flag_qty | s.flag_price
    X = s[["qty_robust_z", "log_price_ratio", "log_rev_ratio", "log_qty"]].to_numpy()
    iso = IsolationForest(n_estimators=300, contamination=contamination, random_state=SEED).fit(X)
    s["iforest_score"] = -iso.score_samples(X)  # higher = more anomalous
    s["flag_iforest"] = iso.predict(X) == -1
    s["flag_any"] = s.flag_rules | s.flag_iforest
    return s


def explain_line(r: pd.Series) -> tuple[str, list[dict[str, object]]]:
    reasons, factors = [], []
    if r.flag_qty:
        reasons.append(
            f"quantity {r.quantity:g} is {r.quantity / max(r.typical_qty, 1):.1f}x the typical line ({r.typical_qty:.0f})"
        )
        factors.append({"feature": "qty_robust_z", "value": round(float(r.qty_robust_z), 2)})
    if r.flag_price:
        reasons.append(
            f"unit price {r.unit_price:g} is {r.price_ratio:.2f}x this SKU's median price this month"
        )
        factors.append({"feature": "price_ratio", "value": round(float(r.price_ratio), 3)})
    if r.flag_iforest and not reasons:
        reasons.append("unusual combination of quantity, price and value (Isolation Forest)")
    factors.append({"feature": "iforest_score", "value": round(float(r.iforest_score), 3)})
    return "; ".join(reasons), factors


def stl_sku_days(sales: pd.DataFrame, min_active_days: int = 60) -> pd.DataFrame:
    daily = sales.groupby(["sku", "order_date"]).revenue.sum().unstack(fill_value=0.0)
    full = pd.date_range(daily.columns.min(), daily.columns.max(), freq="D")
    daily = daily.reindex(columns=full, fill_value=0.0)
    flags = []
    open_days = np.array([d.weekday() != 6 for d in full])  # Sundays closed
    for sku, row in daily.iterrows():
        y = row.to_numpy()
        # STL needs a dense series: skip intermittent SKUs (zeros dominate residuals)
        if np.count_nonzero(y) < min_active_days or np.mean(y[open_days] > 0) < 0.6:
            continue
        res = STL(np.log1p(y), period=7, robust=True).fit().resid
        mad = max(float(np.median(np.abs(res - np.median(res)))), 0.1)
        z = (res - np.median(res)) / (1.4826 * mad)
        for d in np.where(np.abs(z) > Z_STL)[0]:
            flags.append({"sku": sku, "date": full[d], "stl_z": float(z[d]), "revenue": float(y[d])})
    return pd.DataFrame(flags, columns=["sku", "date", "stl_z", "revenue"])


def _prf(pred: np.ndarray, y: np.ndarray) -> dict[str, float]:
    tp = int((pred & y).sum())
    fp = int((pred & ~y).sum())
    fn = int((~pred & y).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
        "flagged": tp + fp,
    }


SPLIT = pd.Timestamp("2025-12-01")
Z_GRID = (2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0)
BAND_GRID = (1.3, 1.5, 1.6, 2.0, 2.5)
CONT_GRID = (0.001, 0.002, 0.005)


def tune(sales: pd.DataFrame, labels: pd.DataFrame) -> dict[str, float]:
    """Select thresholds on the calibration year only (order_date < SPLIT) by F1 of each detector."""
    cal = sales[sales.order_date < SPLIT]
    lab = labels[labels.type.isin(["spike", "price_typo"])]
    key = set(zip(lab.order_no, lab.sku, strict=True))
    feats = line_features(cal)
    y = np.array([(o, k) in key for o, k in zip(feats.order_no, feats.sku, strict=True)])
    best_z = max(Z_GRID, key=lambda z: _prf((feats.qty_robust_z > z).to_numpy(), y)["f1"])
    best_b = max(
        BAND_GRID,
        key=lambda b: _prf(((feats.price_ratio > b) | (feats.price_ratio < 1 / b)).to_numpy(), y)["f1"],
    )
    best_c = max(
        CONT_GRID, key=lambda c: _prf(detect_lines(cal, c, best_z, best_b).flag_iforest.to_numpy(), y)["f1"]
    )
    return {"z_qty": best_z, "price_band": best_b, "contamination": best_c}


def evaluate(sales: pd.DataFrame, labels: pd.DataFrame) -> dict[str, object]:
    params = tune(sales, labels)
    det = detect_lines(sales, params["contamination"], params["z_qty"], params["price_band"])
    det = det[det.order_date >= SPLIT]  # report on the held-out year only
    lab = labels[labels.type.isin(["spike", "price_typo"])]
    lab = lab[pd.to_datetime(lab.date) >= SPLIT]
    key = set(zip(lab.order_no, lab.sku, strict=True))
    y = np.array([(o, k) in key for o, k in zip(det.order_no, det.sku, strict=True)])
    res: dict[str, object] = {
        "protocol": f"thresholds tuned on lines before {SPLIT.date()} (F1), metrics on lines from {SPLIT.date()}",
        "selected_parameters": params,
        "n_lines": len(det),
        "n_labelled_line_anomalies": int(y.sum()),
        "label_types": lab.type.value_counts().to_dict(),
        "line_level": {
            "robust_z_rules": _prf(det.flag_rules.to_numpy(), y),
            "isolation_forest": _prf(det.flag_iforest.to_numpy(), y),
            "combined_or": _prf(det.flag_any.to_numpy(), y),
        },
        "by_type_recall_combined": {
            t: round(
                float(
                    np.mean(
                        [
                            (o, k) in set(zip(det.order_no[det.flag_any], det.sku[det.flag_any], strict=True))
                            for o, k in zip(g.order_no, g.sku, strict=True)
                        ]
                    )
                ),
                4,
            )
            for t, g in lab.groupby("type")
        },
        "duplicate_entries": {
            "labelled": int((labels.type == "duplicate_entry").sum()),
            "handled_by": "ingestion pipeline uniqueness rule (exact duplicates dropped at load)",
        },
    }
    stl = stl_sku_days(sales)
    stl = stl[stl.date >= SPLIT]
    lab_days = set(zip(lab.sku, pd.to_datetime(lab.date), strict=True))
    flagged_days = set(zip(stl.sku, stl.date, strict=True))
    tp = len(lab_days & flagged_days)
    res["series_level_stl"] = {
        "labelled_sku_days": len(lab_days),
        "flagged_sku_days": len(flagged_days),
        "tp": tp,
        "precision": round(tp / len(flagged_days), 4) if flagged_days else 0.0,
        "recall": round(tp / len(lab_days), 4) if lab_days else 0.0,
        "note": "STL flags genuine demand bursts too; precision vs injected labels is a lower bound on usefulness",
    }
    return res
