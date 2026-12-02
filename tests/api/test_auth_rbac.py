"""Authentication and RBAC tests (WP-041, WP-042)."""

from __future__ import annotations

import pytest

from tests.conftest import PASSWORD, auth_headers, login


def test_health_and_security_headers(client) -> None:  # noqa: ANN001
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in r.headers


def test_metrics_prometheus_format(client) -> None:  # noqa: ANN001
    client.get("/health")
    body = client.get("/metrics").text
    assert "aiops_http_requests_total" in body and 'route="/health"' in body


def test_protected_endpoint_requires_token(client) -> None:  # noqa: ANN001
    assert client.get("/analytics/kpis").status_code == 401
    assert client.get("/analytics/kpis", headers={"Authorization": "Bearer garbage"}).status_code == 401


@pytest.mark.db
def test_ready_reports_db(client, migrated_db) -> None:  # noqa: ANN001
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["checks"]["migration"] == "0001"


@pytest.mark.db
def test_login_wrong_password_and_unknown_user_same_error(client, two_tenants) -> None:  # noqa: ANN001
    a = client.post("/auth/login", json={"email": "owner@alpha.example.com", "password": "wrong"})
    b = client.post("/auth/login", json={"email": "nobody@alpha.example.com", "password": "wrong"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


@pytest.mark.db
def test_login_me_refresh_rotation_logout(client, two_tenants) -> None:  # noqa: ANN001
    tokens = login(client, "ops_manager@alpha.example.com")
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()
    assert me["role"] == "ops_manager" and me["tenant_name"].startswith("Tenant Alpha")
    assert "decide_actions" in me["permissions"] and "manage_users" not in me["permissions"]

    new = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert new.status_code == 200
    # rotated: the old refresh token is now dead
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401

    nt = new.json()
    r = client.post("/auth/logout", json={"refresh_token": nt["refresh_token"]},
                    headers={"Authorization": f"Bearer {nt['access_token']}"})
    assert r.status_code == 204
    assert client.post("/auth/refresh", json={"refresh_token": nt["refresh_token"]}).status_code == 401


@pytest.mark.db
def test_login_is_audited(client, two_tenants) -> None:  # noqa: ANN001
    from sqlalchemy import select

    from app.db import tenant_session
    from app.models import AuditLog

    login(client, "owner@beta.example.com", PASSWORD)
    with tenant_session(two_tenants["beta"]["tenant_id"]) as db:
        actions = db.execute(select(AuditLog.action)).scalars().all()
    assert "auth.login" in actions


def test_permission_matrix_rules() -> None:
    from app.rbac import PERMISSIONS, Perm, Role, can_decide, has_perm

    assert PERMISSIONS[Role.OWNER] == frozenset(Perm)
    assert not has_perm("analyst_admin", Perm.DECIDE_ACTIONS)  # admins manage data, not business decisions
    assert has_perm("analyst_admin", Perm.MANAGE_USERS)
    assert not has_perm("sales_manager", Perm.VIEW_SUPPLIERS)
    assert not has_perm("ops_manager", Perm.VIEW_CUSTOMERS)
    assert can_decide("sales_manager", "churn") and not can_decide("sales_manager", "stockout")
    assert can_decide("ops_manager", "stockout") and not can_decide("ops_manager", "churn")
    assert not has_perm("hacker", Perm.VIEW_DASHBOARD)


@pytest.mark.db
def test_rbac_enforced_on_api(client, two_tenants) -> None:  # noqa: ANN001
    # every role may view the dashboard
    for role in ("owner", "ops_manager", "sales_manager", "analyst_admin"):
        assert client.get("/analytics/kpis", headers=auth_headers(client, f"{role}@alpha.example.com")).status_code == 200
