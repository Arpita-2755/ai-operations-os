"""Shared binary-classification workflow for churn (WP-022) and supplier delay (WP-023).

- Candidates: logistic regression (standardised numeric + one-hot categoricals) vs LightGBM.
- Time-aware split: train < validation < test (by cutoff / order date). Never random.
- Calibration: isotonic regression fitted on the validation period (probabilities must mean what they say).
- Threshold: maximises F1 on validation, then frozen and applied to test.
- Metrics on test: precision, recall, F1, ROC-AUC, PR-AUC, Brier score, base rate.
- Explanations: LightGBM -> exact TreeSHAP contributions (`pred_contrib=True`); LR -> coefficient x standardised value.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42


@dataclass
class FittedModel:
    name: str
    model: object
    calibrator: IsotonicRegression
    threshold: float
    features: list[str]
    categorical: list[str]
    metrics: dict[str, float] = field(default_factory=dict)

    def raw_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.model.predict_proba(X[self.features])[:, 1]  # type: ignore[attr-defined]

    def proba(self, X: pd.DataFrame) -> np.ndarray:
        # isotonic steps can output exactly 0 or 1; never show certainty the data cannot support
        return np.clip(self.calibrator.predict(self.raw_proba(X)), 0.01, 0.99)

    def contributions(self, X: pd.DataFrame, top: int = 4) -> list[list[dict[str, object]]]:
        """Top contributing factors per row (log-odds contributions)."""
        Xf = X[self.features]
        if self.name == "lightgbm":
            contrib = self.model.booster_.predict(Xf, pred_contrib=True)[:, :-1]  # type: ignore[attr-defined]
            names = self.features
        else:
            pre: ColumnTransformer = self.model.named_steps["pre"]  # type: ignore[attr-defined]
            lr: LogisticRegression = self.model.named_steps["lr"]  # type: ignore[attr-defined]
            Z = pre.transform(Xf)
            Z = Z.toarray() if hasattr(Z, "toarray") else Z
            contrib = Z * lr.coef_[0]
            names = [n.split("__", 1)[-1] for n in pre.get_feature_names_out()]
        out = []
        for i in range(len(Xf)):
            order = np.argsort(-np.abs(contrib[i]))[:top]
            out.append(
                [
                    {
                        "feature": names[j],
                        "value": _jsonable(Xf.iloc[i].get(names[j], None)) if names[j] in Xf else None,
                        "contribution": round(float(contrib[i, j]), 4),
                    }
                    for j in order
                ]
            )
        return out


def _jsonable(v: object) -> object:
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, float) and np.isnan(v):
        return None
    return v if isinstance(v, int | float | str | bool) or v is None else str(v)


def make_lr(numeric: list[str], categorical: list[str]) -> Pipeline:
    pre = ColumnTransformer(
        [
            ("num", Pipeline([("sc", StandardScaler())]), numeric),
            ("cat", OneHotEncoder(handle_unknown="ignore"), categorical),
        ]
    )
    return Pipeline([("pre", pre), ("lr", LogisticRegression(max_iter=2000, C=1.0, class_weight="balanced"))])


def make_lgb() -> lgb.LGBMClassifier:
    return lgb.LGBMClassifier(
        n_estimators=300,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=25,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        random_state=SEED,
        verbose=-1,
    )


def evaluate(y: np.ndarray, p: np.ndarray, threshold: float) -> dict[str, float]:
    pred = (p >= threshold).astype(int)
    return {
        "n": len(y),
        "base_rate": float(np.mean(y)),
        "threshold": float(threshold),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, p)) if len(set(y)) > 1 else float("nan"),
        "pr_auc": float(average_precision_score(y, p)) if len(set(y)) > 1 else float("nan"),
        "brier": float(brier_score_loss(y, p)),
        "positives_predicted": int(pred.sum()),
    }


def best_threshold(y: np.ndarray, p: np.ndarray) -> float:
    grid = np.unique(np.round(p, 3))
    if len(grid) > 200:
        grid = np.quantile(p, np.linspace(0.01, 0.99, 199))
    scores = [(f1_score(y, (p >= t).astype(int), zero_division=0), t) for t in grid]
    return float(max(scores)[1]) if scores else 0.5


def fit_and_compare(
    train: pd.DataFrame,
    val: pd.DataFrame,
    test: pd.DataFrame,
    features: list[str],
    categorical: list[str],
    target: str,
) -> tuple[dict[str, FittedModel], dict[str, dict[str, dict[str, float]]]]:
    numeric = [f for f in features if f not in categorical]
    candidates = {"logistic_regression": make_lr(numeric, categorical), "lightgbm": make_lgb()}
    fitted: dict[str, FittedModel] = {}
    report: dict[str, dict[str, dict[str, float]]] = {}
    for name, model in candidates.items():
        model.fit(train[features], train[target])
        raw_val = model.predict_proba(val[features])[:, 1]
        cal = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(raw_val, val[target])
        fm = FittedModel(name, model, cal, 0.5, features, categorical)
        p_val = fm.proba(val)
        fm.threshold = best_threshold(val[target].to_numpy(), p_val)
        p_test = fm.proba(test)
        report[name] = {
            "validation": evaluate(val[target].to_numpy(), p_val, fm.threshold),
            "test": evaluate(test[target].to_numpy(), p_test, fm.threshold),
            "test_uncalibrated_brier": {"brier": float(brier_score_loss(test[target], fm.raw_proba(test)))},
        }
        fm.metrics = report[name]["test"]
        fitted[name] = fm
    return fitted, report


def reliability_curve(y: np.ndarray, p: np.ndarray, bins: int = 10) -> list[dict[str, float]]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in itertools.pairwise(edges):
        m = (p >= lo) & (p < hi if hi < 1 else p <= hi)
        if m.sum():
            out.append(
                {
                    "bin": f"{lo:.1f}-{hi:.1f}",
                    "n": int(m.sum()),
                    "mean_pred": float(p[m].mean()),
                    "observed": float(y[m].mean()),
                }
            )
    return out
