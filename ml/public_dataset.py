"""Credibility check on a PUBLIC REAL dataset: UCI Online Retail II (CC BY 4.0, DOI 10.24432/C5CG6D) (WP-063).

python -m ml.public_dataset --xlsx <path to online_retail_II.xlsx>  -> results/public_dataset_forecast_eval.json

The raw file is not committed (download: scripts/download_public_dataset.sh). Only the demand-forecasting comparison is
run (the dataset has no inventory, purchase-order or supplier data). Same rolling-origin protocol and baselines as the
synthetic benchmark, on weekly units of the 200 highest-volume products.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import warnings
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from ml import forecasting
from ml.data import ROOT, TenantFrames

TOP_N = 200


def load(xlsx: Path) -> TenantFrames:
    sheets = pd.read_excel(xlsx, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    df = pd.concat(sheets.values(), ignore_index=True)
    df = df.rename(
        columns={
            "Customer ID": "customer_code",
            "InvoiceDate": "order_date",
            "StockCode": "sku",
            "Quantity": "quantity",
            "Price": "unit_price",
            "Invoice": "order_no",
            "Description": "name",
        }
    )
    n_raw = len(df)
    df = df[~df.order_no.str.startswith("C", na=False)]  # cancellations
    df = df[(df.quantity > 0) & (df.unit_price > 0)].dropna(subset=["sku"])
    df = df[df.sku.str.fullmatch(r"\d{5}[A-Za-z]?", na=False)]  # real products only (drop POST, DOT, M, ...)
    df["order_date"] = pd.to_datetime(df.order_date).dt.normalize()
    df["customer_code"] = df.customer_code.fillna(-1).astype(int).astype(str)
    df["revenue"] = df.quantity * df.unit_price
    df["promo"] = False
    top = df.groupby("sku").quantity.sum().nlargest(TOP_N).index
    df = df[df.sku.isin(top)]
    products = (
        df.groupby("sku").agg(name=("name", "first"), unit_price=("unit_price", "median")).reset_index()
    )
    products["category"] = "retail"
    products["unit_cost"] = products.unit_price * 0.6
    products["supplier_code"] = None
    products["lead_time_days"] = 7.0
    products["min_order_qty"] = 1.0
    customers = pd.DataFrame({"code": df.customer_code.unique()})
    customers["segment"] = "retail"
    customers["region"] = "UK"
    customers["since"] = pd.NaT
    load.stats = {
        "raw_rows": n_raw,
        "clean_rows_top_products": len(df),  # type: ignore[attr-defined]
        "date_range": [str(df.order_date.min().date()), str(df.order_date.max().date())],
    }
    return TenantFrames(
        products=products,
        customers=customers,
        suppliers=pd.DataFrame(columns=["code"]),
        sales=df[
            ["order_no", "order_date", "customer_code", "sku", "quantity", "unit_price", "revenue", "promo"]
        ].reset_index(drop=True),
        inventory=pd.DataFrame(columns=["sku", "snapshot_date", "on_hand", "on_order"]),
        purchase_orders=pd.DataFrame(),
        as_of=df.order_date.max(),
        source="uci_online_retail_ii",
    )


def main() -> None:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", default=str(ROOT / "data/raw/online_retail_II.xlsx"))
    a = ap.parse_args()
    xlsx = Path(a.xlsx)
    sha = hashlib.sha256(xlsx.read_bytes()).hexdigest()
    tf = load(xlsx)
    r = forecasting.rolling_origin_eval(tf)
    r.pop("_predictions")
    res = {
        "dataset": "UCI Online Retail II (real UK online retailer transactions 2009-2011)",
        "license": "CC BY 4.0",
        "doi": "10.24432/C5CG6D",
        "file_sha256": sha,
        "preprocessing": "removed cancellations, non-positive qty/price and non-product codes; top 200 products by "
        "units; weekly (Mon-Sun) units",
        **load.stats,  # type: ignore[attr-defined]
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "script": "python -m ml.public_dataset",
        **r,
    }
    (ROOT / "results/public_dataset_forecast_eval.json").write_text(
        json.dumps(res, indent=2, default=str), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: res[k]
                for k in (
                    "raw_rows",
                    "clean_rows_top_products",
                    "date_range",
                    "best_baseline",
                    "lightgbm_vs_best_baseline_wape_improvement_pct",
                    "interval",
                )
            },
            default=str,
        )
    )
    print(
        {k: round(v["WAPE"], 4) for k, v in res["metrics"].items()},
        "DM p",
        round(res["diebold_mariano"]["p_value"], 3),
    )


if __name__ == "__main__":
    main()
