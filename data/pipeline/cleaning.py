"""Validation, cleaning, normalisation and data-quality scoring (WP-065, Data Science).

Data-quality score (0-100), reported per upload:
    DQ = 100 * (0.30 * completeness + 0.40 * validity + 0.15 * uniqueness + 0.15 * consistency)
- completeness: share of non-empty cells over mapped fields (required fields weighted 2x)
- validity:     share of rows that pass every type/range/reference rule (others are rejected with reasons)
- uniqueness:   1 - share of exact duplicate rows (duplicates are dropped)
- consistency:  share of accepted rows passing cross-field checks (e.g. revenue ~= qty * price within 2 %,
                expected_date >= order_date). Inconsistent rows are kept but flagged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from data.pipeline.schemas import ENTITIES, EntitySchema, FieldSpec

_CURRENCY = re.compile(r"(₹|rs\.?|inr|\$|usd)", re.I)
_UNIT_MULT = {"dozen": 12.0, "doz": 12.0, "dz": 12.0, "pair": 2.0, "pairs": 2.0}
_TRUE = {"y", "yes", "true", "1", "t"}
_FALSE = {"n", "no", "false", "0", "f", ""}
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


@dataclass
class CleanResult:
    entity: str
    accepted: pd.DataFrame
    rejected: list[dict[str, Any]]
    report: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------------------------- parsers
def parse_number(raw: str) -> tuple[float | None, str | None]:
    """Return (value, coercion note). Handles 1,234.50 / ₹ 1,200 / 12 dozen / (15) accounting negatives."""
    s = str(raw).strip()
    if not s:
        return None, None
    note = None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if _CURRENCY.search(s):
        s = _CURRENCY.sub("", s)
        note = "currency symbol removed"
    mult = 1.0
    m = re.match(r"^\s*([-+]?[\d,]*\.?\d+)\s*([a-zA-Z]+)?\s*$", s)
    if not m:
        return None, None
    num, unit = m.group(1), (m.group(2) or "").lower()
    if unit:
        if unit in _UNIT_MULT:
            mult = _UNIT_MULT[unit]
            note = f"unit '{unit}' converted x{mult:g}"
        elif unit in ("pcs", "pc", "nos", "no", "units", "unit", "ea"):
            note = "unit suffix removed"
        else:
            return None, None
    if "," in num:
        note = note or "thousands separator removed"
    try:
        v = float(num.replace(",", "")) * mult
    except ValueError:
        return None, None
    return (-v if neg else v), note


def infer_dayfirst(values: pd.Series) -> bool:
    """Indian business data is usually dd/mm/yyyy; switch to month-first only with evidence."""
    first_gt12 = second_gt12 = 0
    for v in values.astype(str).head(2000):
        m = re.match(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", v)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            first_gt12 += a > 12
            second_gt12 += b > 12
    return not (second_gt12 > 0 and first_gt12 == 0)


def parse_date(raw: str, dayfirst: bool) -> tuple[date | None, str | None]:
    s = str(raw).strip()
    if not s:
        return None, None
    if re.fullmatch(r"\d{5}(\.0+)?", s):  # Excel serial date
        v = float(s)
        if 30000 < v < 60000:
            return (datetime(1899, 12, 30) + timedelta(days=v)).date(), "excel serial date converted"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T].*)?", s):
        try:
            return date.fromisoformat(s[:10]), None
        except ValueError:
            return None, None
    try:
        ts = pd.to_datetime(s, dayfirst=dayfirst, errors="raise")
    except (ValueError, OverflowError, TypeError):
        return None, None
    if pd.isna(ts):
        return None, None
    return ts.date(), "date format normalised"


def parse_bool(raw: str) -> tuple[bool | None, str | None]:
    s = str(raw).strip().lower()
    if s in _TRUE:
        return True, None
    if s in _FALSE:
        return False, None
    return None, None


def normalise_str(raw: str, spec: FieldSpec) -> str:
    s = re.sub(r"\s+", " ", str(raw)).strip()
    if spec.name in ("code", "sku", "customer_code", "supplier_code", "order_no", "po_no"):
        s = s.upper()
    return s


# ------------------------------------------------------------------------------------------------ main
def clean(
    df: pd.DataFrame,
    entity: str,
    mapping: dict[str, str],
    known_refs: dict[str, set[str]] | None = None,
) -> CleanResult:
    """Apply a confirmed mapping, normalise types, validate and score.

    known_refs: entity -> set of codes already present (master data in DB plus this batch); rows that reference
    unknown codes are rejected with an explanatory reason.
    """
    schema: EntitySchema = ENTITIES[entity]
    for f in schema.required:
        if f not in mapping:
            raise ValueError(f"Required field '{f}' is not mapped")
    src = df.reset_index(drop=True)
    n_in = len(src)

    # uniqueness: exact duplicates over mapped source columns
    mapped_cols = list(mapping.values())
    dup_mask = src.duplicated(subset=mapped_cols, keep="first")
    n_dup = int(dup_mask.sum())

    # completeness
    weights, filled = 0.0, 0.0
    for spec in schema.fields:
        if spec.name in mapping:
            w = 2.0 if spec.required else 1.0
            col = src[mapping[spec.name]].astype(str).str.strip()
            weights += w * n_in
            filled += w * float((col != "").sum())
    completeness = filled / weights if weights else 0.0

    dayfirst = {
        f.name: infer_dayfirst(src[mapping[f.name]])
        for f in schema.fields
        if f.type == "date" and f.name in mapping
    }
    out_rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    coercions: dict[str, int] = {}
    reason_counts: dict[str, int] = {}

    for i, row in src.iterrows():
        if dup_mask.iloc[int(i)]:
            continue
        rec: dict[str, Any] = {}
        reasons: list[str] = []
        for spec in schema.fields:
            raw = row[mapping[spec.name]] if spec.name in mapping else ""
            value, note = _parse(raw, spec, dayfirst.get(spec.name, True))
            if note:
                coercions[note] = coercions.get(note, 0) + 1
            if value is None:
                if str(raw).strip() and spec.name in mapping:
                    reasons.append(f"{spec.name}: cannot parse '{str(raw)[:30]}' as {spec.type}")
                elif spec.required:
                    reasons.append(f"{spec.name}: required value missing")
                rec[spec.name] = None
                continue
            reasons += _rule_violations(value, spec)
            rec[spec.name] = value
        if known_refs:
            for fld, ref_entity in schema.references.items():
                v = rec.get(fld)
                if v and ref_entity in known_refs and v not in known_refs[ref_entity]:
                    reasons.append(f"{fld}: unknown {ref_entity[:-1]} '{v}'")
        if reasons:
            for r in reasons:
                key = r.split(":")[0] + ": " + r.split(":")[1].split("'")[0].strip()
                reason_counts[key] = reason_counts.get(key, 0) + 1
            rejected.append(
                {
                    "row_number": int(i) + 2,
                    "reasons": reasons,  # +2: header row + 1-based
                    "raw": {k: str(v)[:200] for k, v in row.items()},
                }
            )
        else:
            out_rows.append(rec)

    accepted = pd.DataFrame(out_rows, columns=[f.name for f in schema.fields])
    consistent = _consistency(accepted, entity)
    n_valid_candidates = n_in - n_dup
    validity = len(accepted) / n_valid_candidates if n_valid_candidates else 0.0
    uniqueness = 1 - n_dup / n_in if n_in else 0.0
    consistency = float(consistent.mean()) if len(accepted) else 0.0
    if len(accepted):
        accepted["_consistent"] = consistent.to_numpy()
    dq = 100 * (0.30 * completeness + 0.40 * validity + 0.15 * uniqueness + 0.15 * consistency)
    report = {
        "entity": entity,
        "rows_in": n_in,
        "duplicates_dropped": n_dup,
        "rows_accepted": len(accepted),
        "rows_rejected": len(rejected),
        "dq_score": round(dq, 1),
        "components": {
            "completeness": round(completeness, 4),
            "validity": round(validity, 4),
            "uniqueness": round(uniqueness, 4),
            "consistency": round(consistency, 4),
        },
        "coercions": dict(sorted(coercions.items(), key=lambda kv: -kv[1])),
        "rejection_reasons": dict(sorted(reason_counts.items(), key=lambda kv: -kv[1])),
        "inconsistent_rows_flagged": int((~consistent).sum()) if len(accepted) else 0,
        "date_order": {k: "day-first" if v else "month-first" for k, v in dayfirst.items()},
        "formula": "100*(0.30*completeness + 0.40*validity + 0.15*uniqueness + 0.15*consistency)",
    }
    return CleanResult(entity, accepted, rejected, report)


def _parse(raw: Any, spec: FieldSpec, dayfirst: bool) -> tuple[Any, str | None]:
    if spec.type in ("float", "int"):
        v, note = parse_number(raw)
        if v is not None and spec.type == "int":
            v = round(v)
        return v, note
    if spec.type == "date":
        return parse_date(raw, dayfirst)
    if spec.type == "bool":
        return parse_bool(raw)
    s = normalise_str(raw, spec)
    return (s or None), None


def _rule_violations(value: Any, spec: FieldSpec) -> list[str]:
    out = []
    if spec.min_value is not None and isinstance(value, float | int) and value < spec.min_value:
        out.append(f"{spec.name}: value {value:g} below minimum {spec.min_value:g}")
    if spec.max_value is not None and isinstance(value, float | int) and value > spec.max_value:
        out.append(f"{spec.name}: value {value:g} above maximum {spec.max_value:g}")
    if spec.max_length is not None and isinstance(value, str) and len(value) > spec.max_length:
        out.append(f"{spec.name}: text longer than {spec.max_length}")
    if (
        spec.type == "date"
        and isinstance(value, date)
        and not (date(2000, 1, 1) <= value <= date(2035, 12, 31))
    ):
        out.append(f"{spec.name}: date {value} outside plausible range")
    return out


def _consistency(df: pd.DataFrame, entity: str) -> pd.Series:
    ok = pd.Series(True, index=df.index)
    if not len(df):
        return ok
    if entity == "sales":
        calc = df["quantity"].astype(float) * df["unit_price"].astype(float)
        rev = pd.to_numeric(df["revenue"], errors="coerce")
        has = rev.notna()
        mismatch = has & (np.abs(rev - calc) > 0.02 * np.maximum(calc, 1.0))
        ok &= ~mismatch
        df.loc[~has, "revenue"] = calc[~has].round(2)  # derive missing revenue (documented coercion)
        df["revenue"] = df["revenue"].astype(float)
        if "promo" in df:
            df["promo"] = df["promo"].fillna(False).astype(bool)
    if entity == "purchase_orders":
        ok &= df["expected_date"] >= df["order_date"]
        rec = df["received_date"].notna()
        ok &= ~rec | (df["received_date"] >= df["order_date"])
    return ok
