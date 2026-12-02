"""Business-impact SIMULATION (WP-073, Data Science). Not a pilot result: replay on SYNTHETIC data under stated assumptions.

python -m ml.simulation -> results/business_simulation.json

Question: if the intelligence layer had been running, how many stockout episodes would have been flagged in advance,
how early, at what false-alert cost, and how much weekly review effort would change?
- Without the layer (status quo assumed): stockouts are discovered when they happen (reactive) and a planner reviews
  every SKU weekly.
- With the layer: every Monday the risk engine (forecasts from a model trained only on data before the replay window)
  flags SKUs with stockout risk >= 0.5 over the next 14 days; the planner reviews only flagged SKUs.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from ml import forecasting, inventory
from ml.data import ROOT, from_csv
from ml.features import forecast_design, weekly_demand, weekly_promo

ASSUMPTIONS = {
    "manual_review_minutes_per_sku_per_week": 2.0,
    "alert_review_minutes_per_flagged_sku": 5.0,
    "fixed_weekly_overview_minutes_with_layer": 30.0,
    "alert_threshold": inventory.ALERT_RISK,
    "warning_window_days": 14,
    "replay_weeks": 20,
    "note": "Minutes are planning assumptions chosen by the team for illustration, NOT measured. Change them and re-run.",
}


def main() -> None:
    import warnings

    warnings.filterwarnings("ignore")
    tf = from_csv("demo")
    labels = pd.read_csv(ROOT / "data/generated/demo/labels_stockouts.csv", parse_dates=["date"])
    weeks, window = ASSUMPTIONS["replay_weeks"], ASSUMPTIONS["warning_window_days"]
    weekly, promo = weekly_demand(tf), weekly_promo(tf)
    end = tf.as_of - pd.Timedelta(days=window)
    t0 = end - pd.Timedelta(weeks=weeks)
    t0_origin = weekly.index[weekly.index <= t0][-1]
    train = forecast_design(weekly, promo, tf.products, forecasting._training_origins(weekly, t0_origin))
    models = forecasting.train_with_cqr(train[train.target_week <= t0_origin].dropna(subset=["y"]), t0_origin)

    def forecaster(asof: pd.Timestamp) -> pd.DataFrame:
        origin = weekly.index[weekly.index <= asof][-1]
        d = forecast_design(weekly, promo, tf.products, [origin], (1,), with_target=False)
        return forecasting.predict(models, d)[["sku", "yhat", "lower", "upper"]]

    bt = inventory.backtest(tf, labels, forecaster, weeks=weeks, window_days=window)
    bt["alert"] = bt.stockout_risk >= ASSUMPTIONS["alert_threshold"]

    # stockout EPISODES = runs of consecutive stockout days per SKU; onset inside the replay window
    lab = labels.sort_values(["sku", "date"])
    lab["new"] = lab.groupby("sku").date.diff().dt.days.fillna(99) > 1
    episodes = lab[lab.new][["sku", "date"]].rename(columns={"date": "onset"})
    first_asof, last_asof = bt["asof"].min(), bt["asof"].max()
    episodes = episodes[
        (episodes.onset > first_asof) & (episodes.onset <= last_asof + pd.Timedelta(days=window))
    ]
    alerts = bt[bt.alert][["sku", "asof"]]
    leads, caught = [], 0
    for e in episodes.itertuples():
        prior = alerts[
            (alerts.sku == e.sku)
            & (alerts["asof"] < e.onset)
            & (alerts["asof"] >= e.onset - pd.Timedelta(days=window))
        ]
        if len(prior):
            caught += 1
            leads.append((e.onset - prior["asof"].min()).days)
    n_ep = len(episodes)
    n_alerts = int(bt.alert.sum())
    false_alerts = int((bt.alert & (bt.label == 0)).sum())
    n_skus = tf.products.sku.nunique()
    manual = ASSUMPTIONS["manual_review_minutes_per_sku_per_week"] * n_skus
    flagged_per_week = bt.groupby("asof").alert.sum()
    layer = (
        ASSUMPTIONS["fixed_weekly_overview_minutes_with_layer"]
        + ASSUMPTIONS["alert_review_minutes_per_flagged_sku"] * flagged_per_week.mean()
    )
    res = {
        "SIMULATION": True,
        "dataset": "SYNTHETIC demo tenant",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "script": "python -m ml.simulation",
        "assumptions": ASSUMPTIONS,
        "replay": {
            "first_monday": str(first_asof.date()),
            "last_monday": str(last_asof.date()),
            "mondays": int(bt["asof"].nunique()),
            "skus": n_skus,
        },
        "stockout_episodes_in_window": n_ep,
        "episodes_flagged_in_advance": caught,
        "share_flagged_in_advance": round(caught / n_ep, 4) if n_ep else None,
        "warning_lead_days": {
            "median": float(np.median(leads)) if leads else None,
            "p25": float(np.percentile(leads, 25)) if leads else None,
            "p75": float(np.percentile(leads, 75)) if leads else None,
        },
        "alerts_raised": n_alerts,
        "alerts_followed_by_stockout_within_14d": n_alerts - false_alerts,
        "false_alert_share": round(false_alerts / n_alerts, 4) if n_alerts else None,
        "weekly_review_minutes": {
            "status_quo_manual_all_skus": round(manual, 1),
            "with_layer_mean": round(float(layer), 1),
            "mean_flagged_skus_per_week": round(float(flagged_per_week.mean()), 1),
        },
        "analyst_hours_saved_per_week": round((manual - float(layer)) / 60, 2),
        "interpretation": "Under the stated assumptions; the stockout episodes are generated by the synthetic simulator, "
        "and avoided stockouts are NOT claimed (the policy was not changed in the replay).",
    }
    (ROOT / "results/business_simulation.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: res[k]
                for k in (
                    "stockout_episodes_in_window",
                    "episodes_flagged_in_advance",
                    "share_flagged_in_advance",
                    "warning_lead_days",
                    "false_alert_share",
                    "weekly_review_minutes",
                    "analyst_hours_saved_per_week",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
