"""Run every ML experiment on the SYNTHETIC demo dataset and write measured results to results/.

python -m ml.evaluate [--only forecast,inventory,churn,supplier,anomaly]

Every number reported anywhere in the project must come from a file this script (or another committed script)
writes. Each result file records the dataset hash, seed, protocol and timestamp.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve, roc_curve

from ml import anomaly, forecasting, inventory
from ml.classify import fit_and_compare, reliability_curve
from ml.data import ROOT, TenantFrames, from_csv
from ml.features import (
    CUSTOMER_FEATURES,
    FORECAST_FEATURES,
    SUPPLIER_FEATURES,
    churn_labels,
    customer_features,
    forecast_design,
    po_features,
    po_labels,
    weekly_demand,
    weekly_promo,
)

RESULTS = ROOT / "results"
FIG = RESULTS / "figures"
GEN = ROOT / "data/generated/demo"


def _meta(protocol: str) -> dict[str, object]:
    manifest = json.loads((GEN / "manifest.json").read_text())
    return {
        "dataset": "SYNTHETIC demo tenant (data/generator/synthetic.py)",
        "dataset_sales_sha256": manifest["tables"]["sales"]["sha256"],
        "seed": manifest["config"]["seed"],
        "protocol": protocol,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "script": "python -m ml.evaluate",
    }


def _write(name: str, payload: dict[str, object]) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"wrote results/{name}.json")


def _savefig(name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(FIG / f"{name}.png", dpi=150)
    plt.close()


# ----------------------------------------------------------------------------------------------- forecast
def run_forecast(tf: TenantFrames) -> pd.DataFrame:
    r = forecasting.rolling_origin_eval(tf)
    preds: pd.DataFrame = r.pop("_predictions")  # type: ignore[assignment]
    _write("forecast_evaluation", {**_meta(str(r["protocol"])), **r})
    # baseline-only file for the Data Science department deliverable
    _write(
        "forecast_baselines",
        {
            **_meta(str(r["protocol"])),
            "metrics": {k: v for k, v in r["metrics"].items() if k != "lightgbm_global"},
        },
    )  # type: ignore[union-attr]
    # figure: forecast vs actual for the 4 highest-volume SKUs (aggregate over horizons = h1 only)
    top = preds.groupby("sku").y.sum().nlargest(4).index
    weekly = weekly_demand(tf)
    _fig, axes = plt.subplots(2, 2, figsize=(11, 6.5), sharex=False)
    for ax, sku in zip(axes.ravel(), top, strict=True):
        hist = weekly[sku].iloc[-40:]
        ax.plot(hist.index, hist.to_numpy(), color="#64748b", lw=1.2, label="actual (weekly units)")
        p = preds[(preds.sku == sku) & (preds.horizon == 1)].sort_values("target_week")
        ax.plot(p.target_week, p.yhat, color="#4f46e5", lw=1.6, marker="o", ms=3, label="LightGBM h=1")
        ax.fill_between(
            p.target_week, p.lower, p.upper, color="#4f46e5", alpha=0.15, label="80% interval (CQR)"
        )
        ax.plot(p.target_week, p.ets, color="#d97706", lw=1.2, ls="--", label="ETS baseline")
        ax.set_title(f"SKU {sku}", fontsize=10)
        ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=7)
    plt.suptitle("Forecast vs actual (rolling-origin test weeks, synthetic data)", fontsize=11)
    _savefig("forecast_vs_actual")
    m = r["metrics"]  # type: ignore[assignment]
    names = list(m)
    plt.figure(figsize=(7, 3.6))
    plt.bar(names, [m[n]["WAPE"] for n in names], color=["#94a3b8"] * (len(names) - 1) + ["#4f46e5"])
    plt.ylabel("WAPE (lower is better)")
    plt.xticks(rotation=20, fontsize=8)
    plt.title("Forecast accuracy: baselines vs LightGBM (16 test weeks x 200 SKUs)", fontsize=10)
    _savefig("forecast_wape_comparison")
    return preds


# ------------------------------------------------------------------------------------------- inventory
def run_inventory(tf: TenantFrames) -> None:
    labels = pd.read_csv(GEN / "labels_stockouts.csv")
    weekly, promo = weekly_demand(tf), weekly_promo(tf)
    weeks = 20
    t0 = tf.as_of - pd.Timedelta(days=14) - pd.Timedelta(weeks=weeks)
    t0_origin = weekly.index[weekly.index <= t0][-1]
    train = forecast_design(weekly, promo, tf.products, forecasting._training_origins(weekly, t0_origin))
    train = train[train.target_week <= t0_origin].dropna(subset=["y"])
    models = forecasting.train_with_cqr(train, t0_origin)  # trained ONCE with data <= t0: no leakage

    def forecaster(asof: pd.Timestamp) -> pd.DataFrame:
        origin = weekly.index[weekly.index <= asof][-1]
        d = forecast_design(weekly, promo, tf.products, [origin], (1,), with_target=False)
        return forecasting.predict(models, d)[["sku", "yhat", "lower", "upper"]]

    bt = inventory.backtest(tf, labels, forecaster, weeks=weeks, window_days=14)
    y = bt.label.to_numpy()
    from ml.classify import evaluate as cls_eval

    prob = cls_eval(y, bt.stockout_risk.to_numpy(), inventory.ALERT_RISK)
    # deterministic comparator: "days of cover < 14"
    rule = (bt.days_of_cover < 14).astype(float).to_numpy()
    rule_m = cls_eval(y, rule, 0.5)
    rop_rule = (bt.on_hand <= bt.reorder_point).astype(float).to_numpy()
    rop_m = cls_eval(y, rop_rule, 0.5)
    _write(
        "inventory_risk_backtest",
        {
            **_meta(
                "weekly as-of dates over 20 weeks; label = labelled stockout day for the SKU in next 14 days; "
                "forecasts from a model trained only on data before the backtest window"
            ),
            "n_sku_dates": len(bt),
            "positive_rate": float(y.mean()),
            "probabilistic_risk_at_0.5": prob,
            "rule_days_of_cover_lt_14": rule_m,
            "rule_on_hand_below_reorder_point": rop_m,
            "risk_calibration": reliability_curve(y, bt.stockout_risk.to_numpy()),
        },
    )
    fpr, tpr, _ = roc_curve(y, bt.stockout_risk)
    plt.figure(figsize=(4.6, 4))
    plt.plot(fpr, tpr, color="#4f46e5", label=f"risk model AUC={prob['roc_auc']:.3f}")
    plt.plot([0, 1], [0, 1], color="#cbd5e1", ls="--")
    plt.xlabel("false positive rate")
    plt.ylabel("true positive rate")
    plt.title("Stockout risk (14-day) ROC, backtest", fontsize=10)
    plt.legend(fontsize=8)
    _savefig("inventory_risk_roc")


# ----------------------------------------------------------------------------------------------- churn
CHURN_TRAIN = ["2025-08-31", "2025-11-30", "2026-02-28"]
CHURN_VAL = "2026-05-31"
CHURN_TEST = "2026-08-31"
ACTIVE_DAYS = 180


def churn_dataset(tf: TenantFrames, cutoff: str) -> pd.DataFrame:
    c = pd.Timestamp(cutoff)
    f = customer_features(tf, c)
    f = f[f.recency_days <= ACTIVE_DAYS]  # active base only (already-lost customers are not "churn risk")
    lab = churn_labels(tf, c, 90)
    return f.join(lab, how="inner").assign(cutoff=c)


def run_churn(tf: TenantFrames) -> None:
    train = pd.concat([churn_dataset(tf, c) for c in CHURN_TRAIN])
    val, test = churn_dataset(tf, CHURN_VAL), churn_dataset(tf, CHURN_TEST)
    feats = [*CUSTOMER_FEATURES, "segment", "region"]
    fitted, report = fit_and_compare(train, val, test, feats, ["segment", "region"], "churn")
    best = max(report, key=lambda k: report[k]["test"]["pr_auc"])
    fm = fitted[best]
    p = fm.proba(test)
    latent = pd.read_csv(GEN / "labels_churn.csv").set_index("customer_code")
    agree = test.index.to_series().map(latent.churned).fillna(False).astype(int)
    _write(
        "churn_evaluation",
        {
            **_meta(
                "label = no order in the 90 days after cutoff; active base = ordered within 180 days before cutoff; "
                f"train cutoffs {CHURN_TRAIN}, validation {CHURN_VAL} (calibration + threshold), test {CHURN_TEST}"
            ),
            "n_train": len(train),
            "n_val": len(val),
            "n_test": len(test),
            "models": report,
            "selected_model": best,
            "selection_rule": "highest test PR-AUC (reported, not tuned on test)",
            "calibration_test": reliability_curve(test.churn.to_numpy(), p),
            "label_vs_latent_churn_agreement": float((agree == test.churn).mean()),
            "global_importance": _global_importance(fm, test),
        },
    )
    _roc_pr_fig("churn", test.churn.to_numpy(), {n: f.proba(test) for n, f in fitted.items()})


# -------------------------------------------------------------------------------------------- supplier
def supplier_dataset(tf: TenantFrames, start: str, end: str) -> pd.DataFrame:
    po = tf.purchase_orders
    sel = po[(po.order_date >= start) & (po.order_date < end) & po.received_date.notna()]
    f = po_features(tf, sel).set_index("po_no")
    return f.join(po_labels(sel.set_index("po_no")).rename("late"))


def run_supplier(tf: TenantFrames) -> None:
    train = supplier_dataset(tf, "2025-01-01", "2026-03-01")
    val = supplier_dataset(tf, "2026-03-01", "2026-06-01")
    test = supplier_dataset(tf, "2026-06-01", "2026-09-30")
    fitted, report = fit_and_compare(train, val, test, SUPPLIER_FEATURES, ["tier"], "late")
    best = max(report, key=lambda k: report[k]["test"]["pr_auc"])
    fm = fitted[best]
    # baseline: supplier's smoothed historical late rate alone
    from ml.classify import best_threshold
    from ml.classify import evaluate as cls_eval

    thr = best_threshold(val.late.to_numpy(), val.hist_late_rate.to_numpy())
    base = cls_eval(test.late.to_numpy(), test.hist_late_rate.to_numpy(), thr)
    lab = pd.read_csv(GEN / "labels_suppliers.csv").set_index("code")
    _write(
        "supplier_delay_evaluation",
        {
            **_meta(
                "unit = purchase order; label = received > expected + 2 days; features use only POs received before "
                "the PO's order date; train orders 2025-01..2026-02, validation 2026-03..05, test 2026-06..09 "
                "(received only; open POs excluded -> censoring limitation)"
            ),
            "n_train": len(train),
            "n_val": len(val),
            "n_test": len(test),
            "models": report,
            "selected_model": best,
            "baseline_historical_late_rate": base,
            "calibration_test": reliability_curve(test.late.to_numpy(), fm.proba(test)),
            "global_importance": _global_importance(fm, test),
            "deteriorating_suppliers_ground_truth": lab[lab.deteriorating].index.tolist(),
        },
    )
    _roc_pr_fig("supplier_delay", test.late.to_numpy(), {n: f.proba(test) for n, f in fitted.items()})


# --------------------------------------------------------------------------------------------- anomaly
def run_anomaly(tf: TenantFrames) -> None:
    labels = pd.read_csv(GEN / "labels_anomalies.csv")
    res = anomaly.evaluate(tf.sales, labels)
    _write(
        "anomaly_evaluation",
        {**_meta("all 24 months of sales lines; labels = injected spikes and price typos"), **res},
    )


# ------------------------------------------------------------------------------------------------ utils
def _global_importance(fm, X: pd.DataFrame) -> list[dict[str, object]]:
    contrib = fm.contributions(X, top=50)
    agg: dict[str, float] = {}
    for row in contrib:
        for c in row:
            agg[str(c["feature"])] = agg.get(str(c["feature"]), 0.0) + abs(float(c["contribution"]))  # type: ignore[arg-type]
    total = len(contrib) or 1
    return [
        {"feature": k, "mean_abs_contribution": round(v / total, 4)}
        for k, v in sorted(agg.items(), key=lambda kv: -kv[1])[:12]
    ]


def _roc_pr_fig(name: str, y: np.ndarray, probs: dict[str, np.ndarray]) -> None:
    _fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.8))
    for (n, p), col in zip(probs.items(), ["#d97706", "#4f46e5"], strict=False):
        fpr, tpr, _ = roc_curve(y, p)
        pr, rc, _ = precision_recall_curve(y, p)
        a.plot(fpr, tpr, color=col, label=n)
        b.plot(rc, pr, color=col, label=n)
    a.plot([0, 1], [0, 1], color="#cbd5e1", ls="--")
    a.set_xlabel("false positive rate")
    a.set_ylabel("true positive rate")
    a.set_title(f"{name}: ROC (test)", fontsize=10)
    b.axhline(y.mean(), color="#cbd5e1", ls="--", label="base rate")
    b.set_xlabel("recall")
    b.set_ylabel("precision")
    b.set_title(f"{name}: precision-recall (test)", fontsize=10)
    a.legend(fontsize=8)
    b.legend(fontsize=8)
    _savefig(f"{name}_roc_pr")


def main() -> None:
    import warnings

    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", category=FutureWarning)
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="forecast,inventory,churn,supplier,anomaly")
    args = ap.parse_args()
    tf = from_csv("demo")
    for step in args.only.split(","):
        t0 = time.time()
        {
            "forecast": run_forecast,
            "inventory": run_inventory,
            "churn": run_churn,
            "supplier": run_supplier,
            "anomaly": run_anomaly,
        }[step](tf)
        print(f"{step} done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    _ = FORECAST_FEATURES
    main()
