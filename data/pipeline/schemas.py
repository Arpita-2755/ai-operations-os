"""Canonical entity schemas for ingestion (WP-064/065, Data Science).

Each field has a type, whether it is required, header synonyms used for automatic column mapping, and simple
validation rules. The upload wizard shows the suggested mapping; the user can confirm or correct it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

FieldType = Literal["str", "float", "int", "date", "bool"]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: FieldType
    required: bool = True
    synonyms: tuple[str, ...] = ()
    min_value: float | None = None
    max_value: float | None = None
    max_length: int | None = None
    description: str = ""


@dataclass(frozen=True)
class EntitySchema:
    name: str
    fields: tuple[FieldSpec, ...]
    key: tuple[str, ...]  # natural key used for de-duplication / upsert
    references: dict[str, str] = field(default_factory=dict)  # field -> referenced entity (by code)
    description: str = ""

    @property
    def required(self) -> list[str]:
        return [f.name for f in self.fields if f.required]

    def get(self, name: str) -> FieldSpec:
        return next(f for f in self.fields if f.name == name)


CODE = 60
ENTITIES: dict[str, EntitySchema] = {
    "suppliers": EntitySchema(
        "suppliers",
        (
            FieldSpec(
                "code",
                "str",
                synonyms=("supplier code", "supplier id", "vendor code", "vendor id", "supp code"),
                max_length=CODE,
            ),
            FieldSpec(
                "name", "str", synonyms=("supplier name", "vendor name", "vendor", "supplier"), max_length=200
            ),
            FieldSpec("country", "str", required=False, synonyms=("origin", "location"), max_length=80),
            FieldSpec(
                "reliability_tier", "str", required=False, synonyms=("tier", "grade", "rating"), max_length=16
            ),
            FieldSpec(
                "nominal_lead_time_days",
                "float",
                required=False,
                synonyms=("lead time", "lead time days", "lt days", "standard lead time"),
                min_value=0,
                max_value=365,
            ),
        ),
        key=("code",),
        description="Supplier / vendor master",
    ),
    "products": EntitySchema(
        "products",
        (
            FieldSpec(
                "sku",
                "str",
                synonyms=(
                    "sku code",
                    "item code",
                    "product code",
                    "item id",
                    "product id",
                    "material code",
                    "part no",
                ),
                max_length=CODE,
            ),
            FieldSpec(
                "name",
                "str",
                synonyms=("product name", "item name", "description", "item description", "material"),
                max_length=200,
            ),
            FieldSpec(
                "category",
                "str",
                required=False,
                synonyms=("product category", "group", "item group", "family"),
                max_length=120,
            ),
            FieldSpec(
                "unit", "str", required=False, synonyms=("uom", "unit of measure", "units"), max_length=20
            ),
            FieldSpec(
                "unit_price",
                "float",
                required=False,
                synonyms=("price", "selling price", "mrp", "rate", "list price"),
                min_value=0,
                max_value=1e7,
            ),
            FieldSpec(
                "unit_cost",
                "float",
                required=False,
                synonyms=("cost", "purchase price", "cost price", "landed cost"),
                min_value=0,
                max_value=1e7,
            ),
            FieldSpec(
                "supplier_code",
                "str",
                required=False,
                synonyms=("supplier", "vendor code", "supplier id", "vendor"),
                max_length=CODE,
            ),
            FieldSpec(
                "lead_time_days",
                "float",
                required=False,
                synonyms=("lead time", "lt", "lead time days"),
                min_value=0,
                max_value=365,
            ),
            FieldSpec(
                "min_order_qty",
                "float",
                required=False,
                synonyms=("moq", "minimum order qty", "min order quantity"),
                min_value=0,
            ),
        ),
        key=("sku",),
        references={"supplier_code": "suppliers"},
        description="Product / item master",
    ),
    "customers": EntitySchema(
        "customers",
        (
            FieldSpec(
                "code",
                "str",
                synonyms=("customer code", "customer id", "cust id", "client id", "party code", "account no"),
                max_length=CODE,
            ),
            FieldSpec(
                "name",
                "str",
                synonyms=("customer name", "client name", "party name", "customer", "account"),
                max_length=200,
            ),
            FieldSpec(
                "segment",
                "str",
                required=False,
                synonyms=("customer segment", "type", "channel", "customer type"),
                max_length=60,
            ),
            FieldSpec(
                "region",
                "str",
                required=False,
                synonyms=("zone", "territory", "area", "state"),
                max_length=80,
            ),
            FieldSpec(
                "since",
                "date",
                required=False,
                synonyms=("customer since", "onboarded", "start date", "created"),
            ),
        ),
        key=("code",),
        description="Customer master",
    ),
    "sales": EntitySchema(
        "sales",
        (
            FieldSpec(
                "order_no",
                "str",
                synonyms=(
                    "order number",
                    "invoice no",
                    "invoice number",
                    "bill no",
                    "so number",
                    "order id",
                    "voucher no",
                ),
                max_length=CODE,
            ),
            FieldSpec(
                "order_date",
                "date",
                synonyms=("date", "invoice date", "bill date", "order dt", "inv date", "transaction date"),
            ),
            FieldSpec(
                "customer_code",
                "str",
                synonyms=("customer code", "customer id", "cust id", "party code", "client id", "customer"),
                max_length=CODE,
            ),
            FieldSpec(
                "sku",
                "str",
                synonyms=("item code", "product code", "sku code", "item id", "material code", "product"),
                max_length=CODE,
            ),
            FieldSpec(
                "quantity",
                "float",
                synonyms=("qty", "units", "quantity sold", "qty sold", "pcs"),
                min_value=0,
                max_value=1e6,
            ),
            FieldSpec(
                "unit_price",
                "float",
                synonyms=("price", "rate", "unit rate", "selling price", "price per unit"),
                min_value=0,
                max_value=1e7,
            ),
            FieldSpec(
                "revenue",
                "float",
                required=False,
                synonyms=("amount", "line total", "net amount", "value", "total", "sales value"),
                min_value=0,
            ),
            FieldSpec(
                "promo", "bool", required=False, synonyms=("promotion", "on promo", "scheme", "discount flag")
            ),
        ),
        key=("order_no", "sku", "customer_code", "order_date", "quantity", "unit_price"),
        references={"customer_code": "customers", "sku": "products"},
        description="Sales order / invoice lines",
    ),
    "inventory_snapshots": EntitySchema(
        "inventory_snapshots",
        (
            FieldSpec(
                "sku",
                "str",
                synonyms=("item code", "product code", "sku code", "material code", "item"),
                max_length=CODE,
            ),
            FieldSpec(
                "snapshot_date", "date", synonyms=("date", "stock date", "as of", "as on", "report date")
            ),
            FieldSpec(
                "on_hand",
                "float",
                synonyms=("stock", "on hand", "closing stock", "qty on hand", "balance", "available"),
                min_value=0,
            ),
            FieldSpec(
                "on_order",
                "float",
                required=False,
                synonyms=("on order", "pending po", "incoming", "in transit"),
                min_value=0,
            ),
        ),
        key=("sku", "snapshot_date"),
        references={"sku": "products"},
        description="Stock on hand per SKU per date",
    ),
    "purchase_orders": EntitySchema(
        "purchase_orders",
        (
            FieldSpec(
                "po_no", "str", synonyms=("po number", "purchase order", "po id", "po"), max_length=CODE
            ),
            FieldSpec(
                "supplier_code",
                "str",
                synonyms=("supplier", "vendor code", "supplier id", "vendor"),
                max_length=CODE,
            ),
            FieldSpec("sku", "str", synonyms=("item code", "product code", "material code"), max_length=CODE),
            FieldSpec("order_date", "date", synonyms=("po date", "date", "ordered on")),
            FieldSpec(
                "expected_date", "date", synonyms=("due date", "expected delivery", "promised date", "eta")
            ),
            FieldSpec(
                "received_date",
                "date",
                required=False,
                synonyms=("grn date", "received on", "delivery date", "receipt date"),
            ),
            FieldSpec("quantity", "float", synonyms=("qty", "order qty", "quantity ordered"), min_value=0),
            FieldSpec("unit_cost", "float", required=False, synonyms=("rate", "price", "cost"), min_value=0),
            FieldSpec("status", "str", required=False, synonyms=("po status", "state"), max_length=20),
        ),
        key=("po_no", "sku"),
        references={"supplier_code": "suppliers", "sku": "products"},
        description="Purchase orders to suppliers",
    ),
}
