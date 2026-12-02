"""Messy CSV/Excel generator + pipeline evaluation (WP-062, Data Science). Data is SYNTHETIC.

Takes clean generated sales lines, renames headers the way real SME exports do, and injects issues with a per-row
ground-truth label. Recoverable issues must be ACCEPTED with the correct value; fatal issues must be REJECTED.

Usage: python -m data.generator.messy  -> writes data/samples/messy_sales.csv, messy_sales.xlsx, messy_products.csv
                                           and results/data_quality_eval.json
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from data.pipeline.cleaning import clean
from data.pipeline.mapping import read_table, suggest_mapping

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {  # canonical -> messy export header
    "order_no": "Invoice No.",
    "order_date": "Inv Date",
    "customer_code": "Party Code",
    "sku": "Item Code",
    "quantity": "Qty",
    "unit_price": "Rate (Rs)",
    "revenue": "Amount",
    "promo": "Scheme",
}
RECOVERABLE = [
    "date_ddmmyyyy",
    "date_text_month",
    "currency_string",
    "thousands_sep",
    "dozen_unit",
    "whitespace_case",
]
FATAL = ["missing_required", "bad_date", "negative_qty", "unknown_customer", "text_in_number"]


def make_messy_sales(seed: int = 123, n: int = 3000) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    src = pd.read_csv(ROOT / "data/generated/demo/sales.csv", dtype=str).sample(n, random_state=seed)
    src = src.reset_index(drop=True)
    truth = []
    rows = []
    for _, r in src.iterrows():
        row = r.to_dict()
        issue = "clean"
        u = rng.random()
        if u < 0.45:
            issue = str(rng.choice(RECOVERABLE))
        elif u < 0.60:
            issue = str(rng.choice(FATAL))
        d = date.fromisoformat(row["order_date"])
        if issue == "date_ddmmyyyy":
            row["order_date"] = d.strftime("%d/%m/%Y")
        elif issue == "date_text_month":
            row["order_date"] = d.strftime("%d %b %Y")
        elif issue == "currency_string":
            row["unit_price"] = f"₹ {float(row['unit_price']):,.2f}"
        elif issue == "thousands_sep":
            row["revenue"] = f"{float(row['revenue']):,.2f}"
        elif issue == "dozen_unit":
            q = float(row["quantity"])
            if q >= 12 and q % 12 == 0:
                row["quantity"] = f"{int(q // 12)} dozen"
            else:
                issue = "clean"
        elif issue == "whitespace_case":
            row["customer_code"] = f"  {row['customer_code'].lower()} "
            row["sku"] = row["sku"].lower()
        elif issue == "missing_required":
            row[str(rng.choice(["order_date", "sku", "quantity"]))] = ""
        elif issue == "bad_date":
            row["order_date"] = str(rng.choice(["31/02/2026", "N/A", "TBD", "2026-13-45"]))
        elif issue == "negative_qty":
            row["quantity"] = f"-{row['quantity']}"
        elif issue == "unknown_customer":
            row["customer_code"] = f"C9{rng.integers(1000, 9999)}"
        elif issue == "text_in_number":
            row["unit_price"] = str(rng.choice(["call for price", "approx", "--"]))
        rows.append(row)
        truth.append(
            {"issue": issue, "expected_accept": issue not in FATAL, **{f"true_{k}": v for k, v in r.items()}}
        )
    messy = pd.DataFrame(rows)
    # exact duplicate rows (double export) appended
    dup_idx = rng.choice(len(messy), size=60, replace=False)
    messy = pd.concat([messy, messy.iloc[dup_idx]], ignore_index=True)
    truth_df = pd.DataFrame(truth)
    truth_df = pd.concat(
        [truth_df, truth_df.iloc[dup_idx].assign(issue="duplicate_row", expected_accept=False)],
        ignore_index=True,
    )
    messy = messy.rename(columns=HEADERS)
    return messy, truth_df


def evaluate(messy: pd.DataFrame, truth: pd.DataFrame) -> dict[str, object]:
    path = ROOT / "data/samples/messy_sales.csv"
    df = read_table(path.read_bytes(), path.name)  # evaluate on the file as a user would upload it
    sug = suggest_mapping(df)
    inv = {v: k for k, v in HEADERS.items()}
    correct = sum(1 for f, col in sug.mapping.items() if inv.get(col) == f)
    mapping_acc = correct / len(HEADERS)
    refs = {
        "customers": set(pd.read_csv(ROOT / "data/generated/demo/customers.csv").code),
        "products": set(pd.read_csv(ROOT / "data/generated/demo/products.csv").sku),
    }
    res = clean(df, "sales", sug.mapping, refs)
    rejected_rows = {r["row_number"] - 2 for r in res.rejected}
    dup_mask = df.duplicated(subset=list(sug.mapping.values()), keep="first").to_numpy()
    per_issue: dict[str, dict[str, float]] = {}
    for issue, grp in truth.groupby("issue"):
        idx = grp.index.to_numpy()
        if issue == "duplicate_row":
            caught = float(dup_mask[idx].mean())
        elif grp.expected_accept.iloc[0]:
            caught = float(np.mean([(i not in rejected_rows) and not dup_mask[i] for i in idx]))
        else:
            caught = float(np.mean([i in rejected_rows for i in idx]))
        per_issue[str(issue)] = {"rows": len(idx), "handled_correctly": round(caught, 4)}
    # value accuracy on accepted recoverable rows: quantity/price/date must equal the clean source
    kept_idx = [i for i in range(len(df)) if i not in rejected_rows and not dup_mask[i]]
    acc = res.accepted.reset_index(drop=True)
    ok = 0
    for j, i in enumerate(kept_idx):
        t = truth.iloc[i]
        a = acc.iloc[j]
        ok += (
            str(a.order_date) == t.true_order_date
            and abs(float(a.quantity) - float(t.true_quantity)) < 1e-6
            and abs(float(a.unit_price) - float(t.true_unit_price)) < 0.01
            and a.customer_code == t.true_customer_code
            and a.sku == t.true_sku
        )
    clean_rows = truth.index[truth.issue == "clean"].to_numpy()
    false_reject = float(np.mean([i in rejected_rows for i in clean_rows]))
    fatal_rows = truth.index[~truth.expected_accept & (truth.issue != "duplicate_row")].to_numpy()
    return {
        "synthetic": True,
        "file": "data/samples/messy_sales.csv",
        "rows_in": len(df),
        "detected_entity": sug.entity,
        "header_mapping_accuracy": round(mapping_acc, 4),
        "mapping": sug.mapping,
        "dq_report": res.report,
        "per_issue": per_issue,
        "fatal_issue_recall": round(float(np.mean([i in rejected_rows for i in fatal_rows])), 4),
        "false_rejection_rate_clean_rows": round(false_reject, 4),
        "value_accuracy_accepted_rows": round(ok / max(len(kept_idx), 1), 4),
        "method": "Issues injected into 3,000 clean synthetic sales lines + 60 exact duplicates; ground truth per row.",
    }


def main() -> None:
    out = ROOT / "data/samples"
    out.mkdir(parents=True, exist_ok=True)
    messy, truth = make_messy_sales()
    messy.to_csv(out / "messy_sales.csv", index=False)
    messy.head(800).to_excel(out / "messy_sales.xlsx", index=False)
    prods = pd.read_csv(ROOT / "data/generated/demo/products.csv").head(40)
    prods.rename(
        columns={
            "sku": "Item Code",
            "name": "Item Description",
            "unit_price": "MRP",
            "category": "Group",
            "unit_cost": "Cost Price",
            "supplier_code": "Vendor Code",
            "lead_time_days": "Lead Time",
            "min_order_qty": "MOQ",
            "unit": "UOM",
        }
    ).to_csv(out / "messy_products.csv", index=False)
    result = evaluate(messy, truth)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/data_quality_eval.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "header_mapping_accuracy",
                    "fatal_issue_recall",
                    "false_rejection_rate_clean_rows",
                    "value_accuracy_accepted_rows",
                )
            }
        )
    )
    print(json.dumps(result["per_issue"]))


if __name__ == "__main__":
    main()
