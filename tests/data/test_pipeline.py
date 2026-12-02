"""Unit tests for the ingestion pipeline (WP-064/065)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from data.pipeline.cleaning import clean, infer_dayfirst, parse_bool, parse_date, parse_number
from data.pipeline.mapping import FileFormatError, read_table, suggest_mapping


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ("1,234.50", 1234.5),
        ("₹ 1,200", 1200.0),
        ("Rs. 99", 99.0),
        ("2 dozen", 24.0),
        ("15 pcs", 15.0),
        ("(15)", -15.0),
        ("", None),
        ("abc", None),
        ("12 kg", None),
    ],
)
def test_parse_number(raw: str, value: float | None) -> None:
    assert parse_number(raw)[0] == value


def test_parse_date_formats() -> None:
    assert parse_date("2026-03-04", True)[0] == date(2026, 3, 4)
    assert parse_date("04/03/2026", True)[0] == date(2026, 3, 4)  # Indian day-first
    assert parse_date("03/04/2026", False)[0] == date(2026, 3, 4)  # month-first when evidence says so
    assert parse_date("4 Mar 2026", True)[0] == date(2026, 3, 4)
    assert parse_date("46085", True)[0] == date(2026, 3, 4)  # Excel serial
    assert parse_date("not a date", True)[0] is None


def test_infer_dayfirst_uses_evidence() -> None:
    assert infer_dayfirst(pd.Series(["25/12/2025", "01/02/2026"])) is True
    assert infer_dayfirst(pd.Series(["12/25/2025", "02/01/2026"])) is False
    assert infer_dayfirst(pd.Series(["01/02/2026"])) is True  # ambiguous -> regional default


def test_parse_bool() -> None:
    assert parse_bool("Yes")[0] is True and parse_bool("0")[0] is False and parse_bool("maybe")[0] is None


def test_mapping_detects_sales_with_renamed_headers() -> None:
    df = pd.DataFrame(
        {
            "Invoice No": ["A1"],
            "Inv Date": ["01/02/2026"],
            "Party Code": ["c1"],
            "Item Code": ["p1"],
            "Qty": ["3"],
            "Rate": ["10"],
            "Amount": ["30"],
        }
    )
    s = suggest_mapping(df)
    assert s.entity == "sales"
    assert s.mapping["order_no"] == "Invoice No" and s.mapping["order_date"] == "Inv Date"
    assert s.mapping["customer_code"] == "Party Code" and s.mapping["sku"] == "Item Code"
    assert s.mapping["quantity"] == "Qty" and s.mapping["unit_price"] == "Rate"
    assert not s.missing_required


def test_clean_rejects_and_scores() -> None:
    df = pd.DataFrame(
        {
            "order_no": ["a1", "a2", "a3", "a3", "a4", "a5"],
            "order_date": ["01/02/2026", "02/02/2026", "bad", "bad", "03/02/2026", "04/02/2026"],
            "customer_code": ["c1", "c1", "c1", "c1", "cX", "c1"],
            "sku": ["p1", "p1", "p1", "p1", "p1", "p1"],
            "quantity": ["2", "-1", "1", "1", "1", "3"],
            "unit_price": ["10", "10", "10", "10", "10", "10"],
            "revenue": ["20", "", "10", "10", "10", "99"],
        }
    )
    m = {c: c for c in df.columns}
    r = clean(df, "sales", m, {"customers": {"C1"}, "products": {"P1"}})
    rep = r.report
    assert rep["duplicates_dropped"] == 1
    assert rep["rows_accepted"] == 2  # a1 and a5 (a5 kept but flagged inconsistent)
    assert rep["rows_rejected"] == 3  # negative qty, bad date, unknown customer
    assert rep["inconsistent_rows_flagged"] == 1
    reasons = " | ".join(" ".join(x["reasons"]) for x in r.rejected)
    assert "below minimum" in reasons and "cannot parse" in reasons and "unknown customer" in reasons
    assert 0 < rep["dq_score"] < 100
    assert r.accepted.loc[0, "customer_code"] == "C1"  # codes normalised to upper case


def test_clean_derives_missing_revenue() -> None:
    df = pd.DataFrame(
        {
            "order_no": ["a"],
            "order_date": ["2026-01-01"],
            "customer_code": ["c"],
            "sku": ["p"],
            "quantity": ["4"],
            "unit_price": ["2.5"],
            "revenue": [""],
        }
    )
    r = clean(df, "sales", {c: c for c in df.columns})
    assert r.accepted.loc[0, "revenue"] == 10.0


def test_read_table_rejects_fake_excel_and_sniffs_semicolons() -> None:
    with pytest.raises(FileFormatError):
        read_table(b"not a zip", "x.xlsx")
    df = read_table(b"a;b\n1;2\n", "x.csv")
    assert list(df.columns) == ["a", "b"]
    with pytest.raises(FileFormatError):
        read_table(b"x", "evil.exe")
