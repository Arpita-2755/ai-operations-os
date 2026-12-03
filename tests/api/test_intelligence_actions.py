"""Prediction-store APIs, Action Center decisions (human approval + audit) and admin endpoints."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from tests.conftest import auth_headers

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def seeded(two_tenants):
    from app.db import tenant_session
    from app.models import ActionItem, Customer, Prediction, Product

    tid = two_tenants["alpha"]["tenant_id"]
    ts = datetime(2026, 11, 30, tzinfo=UTC)
    common = {"tenant_id": tid, "model_version": "test-v1", "data_timestamp": ts, "run_id": "t"}
    ids = {}
    with tenant_session(tid) as db:
        db.add(Customer(tenant_id=tid, code="C-T1", name="Test customer (synthetic)"))
        db.add(Product(tenant_id=tid, sku="SKU-alpha-F", name="forecast test product", unit_price=5))
        db.add_all(
            [
                Prediction(
                    kind="stockout",
                    entity_type="product",
                    entity_id="SKU-alpha-1",
                    value=0.84,
                    label="high",
                    factors=[{"feature": "on_hand", "value": 320}],
                    model_name="stockout_risk_engine",
                    supporting={"on_hand": 320, "days_to_stockout": 4, "excess_stock": False},
                    **common,
                ),
                Prediction(
                    kind="churn",
                    entity_type="customer",
                    entity_id="C-T1",
                    value=0.72,
                    label="high",
                    factors=[{"feature": "recency_days", "value": 80, "contribution": 1.2}],
                    model_name="churn",
                    supporting={"recency_days": 80},
                    **common,
                ),
                Prediction(
                    kind="forecast",
                    entity_type="product",
                    entity_id="SKU-alpha-F",
                    value=40,
                    lower=30,
                    upper=55,
                    confidence=0.8,
                    label="h1",
                    target_date=date(2026, 12, 6),
                    model_name="lgbm",
                    factors=[],
                    supporting={},
                    **common,
                ),
            ]
        )
        for kind in ("stockout", "churn"):
            a = ActionItem(
                tenant_id=tid,
                kind=kind,
                entity_type="x",
                entity_id=f"E-{kind}",
                entity_label=kind,
                title=f"{kind} action",
                why="because",
                recommendation="do it",
                priority=80.0,
                model_version="test-v1",
                data_timestamp=ts,
            )
            db.add(a)
            db.flush()
            ids[kind] = a.id
    return ids


def test_inventory_risk_has_explanations(client, seeded) -> None:
    r = client.get("/inventory/risk", headers=auth_headers(client, "ops_manager@alpha.example.com"))
    assert r.status_code == 200
    p = r.json()[0]
    assert p["value"] == 0.84 and p["factors"] and p["model_version"] == "test-v1" and p["data_timestamp"]


def test_role_permissions_on_intelligence(client, seeded) -> None:
    sales = auth_headers(client, "sales_manager@alpha.example.com")
    assert client.get("/inventory/risk", headers=sales).status_code == 403  # sales cannot view inventory
    assert client.get("/customers/risk", headers=sales).status_code == 200
    ops = auth_headers(client, "ops_manager@alpha.example.com")
    assert client.get("/customers/risk", headers=ops).status_code == 403


def test_forecast_series_and_unknown_sku(client, seeded) -> None:
    h = auth_headers(client, "owner@alpha.example.com")
    r = client.get("/forecasts/SKU-alpha-F", headers=h)
    assert r.status_code == 200 and r.json()["forecast"][0]["upper"] == 55
    assert client.get("/forecasts/NOPE", headers=h).status_code == 404


def test_actions_filtered_by_role(client, seeded) -> None:
    ops = client.get("/actions", headers=auth_headers(client, "ops_manager@alpha.example.com")).json()
    sales = client.get("/actions", headers=auth_headers(client, "sales_manager@alpha.example.com")).json()
    assert {a["kind"] for a in ops} == {"stockout"}
    assert {a["kind"] for a in sales} == {"churn"}


def test_decision_rules_and_audit(client, seeded, two_tenants) -> None:
    sales = auth_headers(client, "sales_manager@alpha.example.com")
    # sales manager cannot approve a stockout action
    r = client.post(f"/actions/{seeded['stockout']}/decision", json={"decision": "approve"}, headers=sales)
    assert r.status_code == 403
    # analyst/admin has no decide permission at all
    r = client.post(
        f"/actions/{seeded['churn']}/decision",
        json={"decision": "approve"},
        headers=auth_headers(client, "analyst_admin@alpha.example.com"),
    )
    assert r.status_code == 403
    # other tenant cannot even see it
    r = client.post(
        f"/actions/{seeded['churn']}/decision",
        json={"decision": "approve"},
        headers=auth_headers(client, "owner@beta.example.com"),
    )
    assert r.status_code == 404
    # sales manager approves churn action -> audited
    r = client.post(
        f"/actions/{seeded['churn']}/decision",
        json={"decision": "approve", "note": "called client"},
        headers=sales,
    )
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert (
        client.post(
            f"/actions/{seeded['churn']}/decision", json={"decision": "reject"}, headers=sales
        ).status_code
        == 409
    )
    audit = client.get(
        "/audit?action=action.", headers=auth_headers(client, "analyst_admin@alpha.example.com")
    ).json()
    assert any(a["action"] == "action.approve" and a["details"]["note"] == "called client" for a in audit)


def test_snooze_sets_until(client, seeded) -> None:
    ops = auth_headers(client, "ops_manager@alpha.example.com")
    r = client.post(
        f"/actions/{seeded['stockout']}/decision", json={"decision": "snooze", "snooze_days": 3}, headers=ops
    )
    assert r.status_code == 200 and r.json()["snoozed_until"]


def test_user_admin_permissions(client, two_tenants) -> None:
    assert (
        client.get("/users", headers=auth_headers(client, "ops_manager@alpha.example.com")).status_code == 403
    )
    admin = auth_headers(client, "analyst_admin@alpha.example.com")
    users = client.get("/users", headers=admin).json()
    assert users and all(u["email"].endswith("@alpha.example.com") for u in users)
    r = client.post(
        "/users",
        headers=admin,
        json={
            "email": "new.user@alpha.example.com",
            "full_name": "New User",
            "role": "sales_manager",
            "password": "Str0ng-passw0rd-2026",
        },
    )
    assert r.status_code == 201
    dup = client.post(
        "/users",
        headers=admin,
        json={
            "email": "new.user@alpha.example.com",
            "full_name": "Again",
            "role": "sales_manager",
            "password": "Str0ng-passw0rd-2026",
        },
    )
    assert dup.status_code == 409


def test_exceptions_and_models(client, seeded) -> None:
    h = auth_headers(client, "owner@alpha.example.com")
    e = client.get("/analytics/exceptions", headers=h).json()
    assert e["stockout_high"] == 1 and e["churn_high"] == 1
    m = client.get("/models", headers=h).json()
    assert {x["kind"] for x in m["in_use"]} >= {"stockout", "churn", "forecast"}


def test_drilldown_decline_and_revenue_orders(client, seeded) -> None:
    h = auth_headers(client, "owner@alpha.example.com")
    for order in ("decline", "revenue"):
        for dim in ("product", "customer", "category", "region", "segment"):
            r = client.get(f"/analytics/top?dimension={dim}&order={order}", headers=h)
            assert r.status_code == 200, (dim, order, r.text)
    assert client.get("/analytics/top?dimension=evil;drop", headers=h).status_code == 422


def test_admin_cannot_escalate_to_owner(client, two_tenants) -> None:
    admin = auth_headers(client, "analyst_admin@alpha.example.com")
    r = client.post(
        "/users",
        headers=admin,
        json={
            "email": "evil.owner@alpha.example.com",
            "full_name": "Evil",
            "role": "owner",
            "password": "Str0ng-passw0rd-2026",
        },
    )
    assert r.status_code == 403
    me = client.get("/auth/me", headers=admin).json()
    assert client.patch(f"/users/{me['user_id']}", headers=admin, json={"role": "owner"}).status_code == 400
    owner_id = two_tenants["alpha"]["users"]["owner@alpha.example.com"]
    assert client.patch(f"/users/{owner_id}", headers=admin, json={"is_active": False}).status_code == 403
    short = client.post(
        "/users",
        headers=admin,
        json={
            "email": "short.pw@alpha.example.com",
            "full_name": "Short",
            "role": "sales_manager",
            "password": "short-pass1",
        },
    )
    assert short.status_code == 422
