"""Demand forecasting: baselines (WP-069, Data Science) vs LightGBM global model (WP-020, AI/ML).

Evaluation protocol (rolling origin, time-aware): 4 forecast origins, each forecasting horizons h = 1..4 weeks, so the
last 16 complete weeks are predicted out-of-sample. For each origin the model is retrained using only targets dated
<= origin. Metrics: MAE, RMSE, WAPE = sum|y - yhat| / sum|y| (MAPE is not reported: many SKU-weeks are zero).
Uncertainty: LightGBM quantile models (q = 0.1, 0.9) give an 80 % prediction interval; empirical coverage is reported.
"""

from __future__ import annotations

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from ml.data import TenantFrames
from ml.features import FORECAST_FEATURES, forecast_design, weekly_demand, weekly_promo

SEED = 42
LGB_PARAMS = dict(
    n_estimators=400,
    learning_rate=0.04,
    num_leaves=31,
    min_child_samples=20,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    random_state=SEED,
    verbose=-1,
)
HORIZONS = (1, 2, 3, 4)


def metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float]:
    e = y - yhat
    return {
        "MAE": float(np.mean(np.abs(e))),
        "RMSE": float(np.sqrt(np.mean(e**2))),
        "WAPE": float(np.sum(np.abs(e)) / max(np.sum(np.abs(y)), 1e-9)),
        "bias": float(np.sum(yhat - y) / max(np.sum(np.abs(y)), 1e-9)),
    }


def _ets_forecast(history: np.ndarray, steps: int) -> np.ndarray:
    if np.count_nonzero(history) < 4:
        return np.full(steps, history[-13:].mean())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            fit = ExponentialSmoothing(
                history + 1e-3, trend="add", damped_trend=True, initialization_method="estimated"
            ).fit()
            return np.clip(fit.forecast(steps), 0, None)
        except (ValueError, np.linalg.LinAlgError):
            return np.full(steps, history[-13:].mean())


def train_models(train: pd.DataFrame) -> dict[str, lgb.LGBMRegressor]:
    X, y = train[FORECAST_FEATURES], train["y"]
    point = lgb.LGBMRegressor(objective="tweedie", tweedie_variance_power=1.3, **LGB_PARAMS).fit(X, y)
    lo = lgb.LGBMRegressor(objective="quantile", alpha=0.1, **LGB_PARAMS).fit(X, y)
    hi = lgb.LGBMRegressor(objective="quantile", alpha=0.9, **LGB_PARAMS).fit(X, y)
    return {"point": point, "lo": lo, "hi": hi}


CAL_WEEKS = 4
ALPHA = 0.2  # 80 % interval


def train_with_cqr(train: pd.DataFrame, origin: pd.Timestamp) -> dict[str, object]:
    """Point model on all training targets; quantile models on targets <= origin - CAL_WEEKS; conformal margins
    (per horizon) from the held-out calibration weeks (conformalized quantile regression, Romano et al. 2019)."""
    models: dict[str, object] = dict(train_models(train))
    cal_cut = origin - pd.Timedelta(weeks=CAL_WEEKS)
    fit_part, cal = train[train.target_week <= cal_cut], train[train.target_week > cal_cut]
    q = train_models(fit_part)
    models["lo"], models["hi"] = q["lo"], q["hi"]
    margins = {}
    for h, g in cal.groupby("horizon"):
        lo = q["lo"].predict(g[FORECAST_FEATURES])
        hi = q["hi"].predict(g[FORECAST_FEATURES])
        scores = np.maximum(lo - g.y.to_numpy(), g.y.to_numpy() - hi)
        n = len(scores)
        level = min(1.0, np.ceil((n + 1) * (1 - ALPHA)) / n)
        margins[int(h)] = float(np.quantile(scores, level))
    models["cqr_margins"] = margins
    return models


def predict(models: dict[str, object], design: pd.DataFrame) -> pd.DataFrame:
    X = design[FORECAST_FEATURES]
    point = np.clip(models["point"].predict(X), 0, None)  # type: ignore[union-attr]
    lo = models["lo"].predict(X)  # type: ignore[union-attr]
    hi = models["hi"].predict(X)  # type: ignore[union-attr]
    margins = models.get("cqr_margins", {})
    m = design.horizon.map(lambda h: margins.get(int(h), 0.0)).to_numpy()  # type: ignore[union-attr]
    lo, hi = np.clip(lo - m, 0, None), np.clip(hi + m, 0, None)
    lo, hi = np.minimum(lo, point), np.maximum(hi, point)
    return design.assign(yhat=point, lower=lo, upper=hi)


def _training_origins(weekly: pd.DataFrame, upto: pd.Timestamp) -> list[pd.Timestamp]:
    idx = weekly.index
    return [t for t in idx[52:] if t + pd.Timedelta(weeks=1) <= upto]


def rolling_origin_eval(tf: TenantFrames, n_origins: int = 4) -> dict[str, object]:
    weekly, promo = weekly_demand(tf), weekly_promo(tf)
    idx = weekly.index
    origins = [idx[-1 - 4 * k - 4] for k in reversed(range(n_origins))]
    preds = []
    for origin in origins:
        train_origins = _training_origins(weekly, origin)
        train = forecast_design(weekly, promo, tf.products, train_origins, HORIZONS)
        train = train[train.target_week <= origin].dropna(subset=["y"])
        models = train_with_cqr(train, origin)
        test = predict(models, forecast_design(weekly, promo, tf.products, [origin], HORIZONS))
        raw = predict(
            {**models, "cqr_margins": {}}, forecast_design(weekly, promo, tf.products, [origin], HORIZONS)
        )
        test["raw_lower"], test["raw_upper"] = raw.lower.to_numpy(), raw.upper.to_numpy()
        hist = weekly.loc[:origin]
        test["naive"] = test.lag1
        test["seasonal_naive"] = test.same_week_last_year
        test["moving_avg_4"] = test.roll4
        ets = {sku: _ets_forecast(hist[sku].to_numpy(), max(HORIZONS)) for sku in weekly.columns}
        test["ets"] = [ets[s][h - 1] for s, h in zip(test.sku, test.horizon, strict=True)]
        preds.append(test)
    allp = pd.concat(preds, ignore_index=True)
    y = allp.y.to_numpy()
    models_cols = {
        "naive": "naive",
        "seasonal_naive": "seasonal_naive",
        "moving_avg_4": "moving_avg_4",
        "ets_damped_holt": "ets",
        "lightgbm_global": "yhat",
    }
    table = {name: metrics(y, allp[col].to_numpy()) for name, col in models_cols.items()}
    by_h = {
        name: {int(h): metrics(g.y.to_numpy(), g[col].to_numpy())["WAPE"] for h, g in allp.groupby("horizon")}
        for name, col in models_cols.items()
    }
    baselines = {k: v for k, v in table.items() if k != "lightgbm_global"}
    best_base = min(baselines, key=lambda k: baselines[k]["WAPE"])
    coverage = float(np.mean((y >= allp.lower) & (y <= allp.upper)))
    raw_coverage = float(np.mean((y >= allp.raw_lower) & (y <= allp.raw_upper)))
    width = float(np.mean(allp.upper - allp.lower))
    dm = diebold_mariano(allp, "yhat", models_cols[best_base])
    boot = bootstrap_wape_diff(allp, "yhat", models_cols[best_base])
    return {
        "protocol": f"rolling origin, {n_origins} origins x horizons {list(HORIZONS)} weeks; last {4 * n_origins} weeks",
        "origins": [str(o.date()) for o in origins],
        "n_predictions": len(allp),
        "n_skus": int(allp.sku.nunique()),
        "metrics": table,
        "wape_by_horizon": by_h,
        "best_baseline": best_base,
        "lightgbm_vs_best_baseline_wape_improvement_pct": round(
            100 * (table[best_base]["WAPE"] - table["lightgbm_global"]["WAPE"]) / table[best_base]["WAPE"], 2
        ),
        "interval": {
            "method": "LightGBM quantile (0.1/0.9) + conformal calibration (CQR, 4 weeks)",
            "nominal": 0.80,
            "empirical_coverage": round(coverage, 4),
            "raw_quantile_coverage_before_conformal": round(raw_coverage, 4),
            "mean_width_units": round(width, 3),
        },
        "diebold_mariano": dm,
        "bootstrap_wape_difference": boot,
        "_predictions": allp,
    }


def diebold_mariano(df: pd.DataFrame, a: str, b: str) -> dict[str, float]:
    """DM test on weekly aggregated absolute-error differentials (HLN small-sample correction, h=1 variance)."""
    d = (np.abs(df.y - df[a]) - np.abs(df.y - df[b])).groupby(df.target_week).sum().to_numpy()
    n = len(d)
    mean, var = d.mean(), d.var(ddof=1)
    dm = mean / np.sqrt(var / n) if var > 0 else 0.0
    hln = dm * np.sqrt((n + 1 - 2 + 0) / n)
    p = 2 * (1 - stats.t.cdf(abs(hln), df=n - 1))
    return {
        "n_weeks": n,
        "mean_loss_diff": float(mean),
        "dm_stat": float(hln),
        "p_value": float(p),
        "interpretation": "negative mean = first model has lower absolute error",
    }


def bootstrap_wape_diff(df: pd.DataFrame, a: str, b: str, n_boot: int = 2000) -> dict[str, float]:
    rng = np.random.default_rng(SEED)
    g = df.groupby("sku")
    abs_a = g.apply(lambda x: np.abs(x.y - x[a]).sum()).to_numpy()
    abs_b = g.apply(lambda x: np.abs(x.y - x[b]).sum()).to_numpy()
    tot = g.y.sum().to_numpy()
    diffs = []
    for _ in range(n_boot):
        i = rng.integers(0, len(tot), len(tot))
        diffs.append((abs_a[i].sum() - abs_b[i].sum()) / max(tot[i].sum(), 1e-9))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "wape_diff_point": float((abs_a.sum() - abs_b.sum()) / tot.sum()),
        "ci95_low": float(lo),
        "ci95_high": float(hi),
        "n_boot": n_boot,
        "resampling_unit": "SKU",
    }


def fit_production(tf: TenantFrames) -> tuple[dict[str, object], pd.DataFrame, pd.DataFrame]:
    """Train on all history and forecast the next 4 weeks from the last complete week."""
    weekly, promo = weekly_demand(tf), weekly_promo(tf)
    last = weekly.index[-1]
    train = forecast_design(weekly, promo, tf.products, _training_origins(weekly, last), HORIZONS)
    train = train[train.target_week <= last].dropna(subset=["y"])
    models = train_with_cqr(train, last)
    design = forecast_design(weekly, promo, tf.products, [last], HORIZONS, with_target=False)
    return models, predict(models, design), weekly
