"""Cross-tenant penetration tests (Outcome O5, WP-043). Every attack here MUST fail.

These run against real Postgres with the production migration, so they exercise the actual RLS policies, the
non-bypass `aiops_app` role and the append-only audit trigger — not mocks.
"""

from __future__ import annotations

import uuid

import jwt
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from tests.conftest import auth_headers

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def products(two_tenants):
    from app.db import tenant_session
    from app.models import Product

    ids = {}
    for slug, info in two_tenants.items():
        with tenant_session(info["tenant_id"]) as db:
            p = Product(
                tenant_id=info["tenant_id"], sku=f"SKU-{slug}-1", name=f"{slug} widget", unit_price=10
            )
            db.add(p)
            db.flush()
            ids[slug] = p.id
    return ids


def test_tenant_sees_only_own_rows(two_tenants, products) -> None:
    from app.db import tenant_session
    from app.models import Product, User

    with tenant_session(two_tenants["alpha"]["tenant_id"]) as db:
        skus = {p.sku for p in db.execute(select(Product)).scalars()}
        emails = {u.email for u in db.execute(select(User)).scalars()}
    assert "SKU-alpha-1" in skus and not any("beta" in k for k in skus)  # never sees the other tenant
    assert emails and all(e.endswith("@alpha.example.com") for e in emails)


def test_cannot_read_other_tenant_row_by_primary_key(two_tenants, products) -> None:
    from app.db import tenant_session
    from app.models import Product

    with tenant_session(two_tenants["alpha"]["tenant_id"]) as db:
        assert db.get(Product, products["beta"]) is None


def test_cannot_insert_row_for_other_tenant(two_tenants) -> None:
    from app.db import tenant_session
    from app.models import Product

    with (
        pytest.raises((DBAPIError, ProgrammingError)) as exc,
        tenant_session(two_tenants["alpha"]["tenant_id"]) as db,
    ):
        db.add(Product(tenant_id=two_tenants["beta"]["tenant_id"], sku="EVIL-1", name="smuggled"))
        db.flush()
    assert "row-level security" in str(exc.value).lower()


def test_cannot_update_or_delete_other_tenant_rows(two_tenants, products) -> None:
    from app.db import tenant_session

    with tenant_session(two_tenants["alpha"]["tenant_id"]) as db:
        upd = db.execute(text("UPDATE products SET name='pwned' WHERE id=:i"), {"i": products["beta"]})
        dele = db.execute(text("DELETE FROM products WHERE id=:i"), {"i": products["beta"]})
        assert upd.rowcount == 0
        assert dele.rowcount == 0
    with tenant_session(two_tenants["beta"]["tenant_id"]) as db:
        assert (
            db.execute(text("SELECT name FROM products WHERE id=:i"), {"i": products["beta"]}).scalar()
            == "beta widget"
        )


def test_cannot_move_own_row_into_other_tenant(two_tenants, products) -> None:
    from app.db import tenant_session

    with (
        pytest.raises((DBAPIError, ProgrammingError)),
        tenant_session(two_tenants["alpha"]["tenant_id"]) as db,
    ):
        db.execute(
            text("UPDATE products SET tenant_id=:b WHERE id=:i"),
            {"b": two_tenants["beta"]["tenant_id"], "i": products["alpha"]},
        )


def test_app_role_without_tenant_context_sees_nothing(migrated_db, two_tenants, products) -> None:
    from app.db import system_session

    with system_session() as db:
        db.execute(text("SET LOCAL ROLE aiops_app"))
        assert db.execute(text("SELECT count(*) FROM products")).scalar() == 0
        assert db.execute(text("SELECT count(*) FROM users")).scalar() == 0
        db.rollback()


def test_app_role_cannot_call_auth_bypass_functions(migrated_db) -> None:
    from app.db import system_session

    with pytest.raises((DBAPIError, ProgrammingError)) as exc, system_session() as db:
        db.execute(text("SET LOCAL ROLE aiops_app"))
        db.execute(text("SELECT * FROM auth_lookup_user('owner@beta.example.com')"))
    assert "permission denied" in str(exc.value).lower()


def test_tenant_context_cannot_be_overridden_by_sql_comment_injection(two_tenants) -> None:
    from app.db import tenant_session

    # tenant id is parsed as a UUID before it reaches SQL
    with pytest.raises(ValueError), tenant_session(f"{two_tenants['alpha']['tenant_id']}' OR '1'='1"):
        pass


def test_audit_log_is_append_only(two_tenants) -> None:
    from app.db import tenant_session
    from app.models import AuditLog

    tid = two_tenants["alpha"]["tenant_id"]
    with tenant_session(tid) as db:
        db.add(AuditLog(tenant_id=tid, action="test.event"))
    for stmt in ("UPDATE audit_log SET action='tampered'", "DELETE FROM audit_log"):
        with pytest.raises((DBAPIError, ProgrammingError)), tenant_session(tid) as db:
            db.execute(text(stmt))
    with tenant_session(tid) as db:
        assert (
            db.execute(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "tampered")
            ).scalar()
            == 0
        )


def test_api_kpis_are_tenant_scoped(client, two_tenants, products) -> None:
    r = client.get("/analytics/kpis", headers=auth_headers(client, "owner@alpha.example.com"))
    assert r.status_code == 200
    from app.db import tenant_session

    with tenant_session(two_tenants["alpha"]["tenant_id"]) as db:
        own = db.execute(text("SELECT count(*) FROM products")).scalar()
    assert r.json()["products"] == own  # only alpha's products are counted (beta's are invisible)


def test_forged_token_for_other_tenant_is_rejected(client, two_tenants) -> None:
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "tid": str(two_tenants["beta"]["tenant_id"]),
            "role": "owner",
            "type": "access",
            "exp": 9999999999,
        },
        "attacker-guessed-secret",
        algorithm="HS256",
    )
    r = client.get("/analytics/kpis", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_alg_none_token_rejected(client, two_tenants) -> None:
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "tid": str(two_tenants["beta"]["tenant_id"]),
            "role": "owner",
            "type": "access",
            "exp": 9999999999,
        },
        key=None,
        algorithm="none",
    )
    r = client.get("/analytics/kpis", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_kpi_views_respect_rls(two_tenants, products) -> None:
    """Views are security_invoker: a tenant sees only its own rows through every KPI view."""
    from app.db import tenant_session

    for view in (
        "v_product_kpis",
        "v_customer_rfm",
        "v_supplier_performance",
        "v_inventory_latest",
        "v_daily_sales",
    ):
        with tenant_session(two_tenants["alpha"]["tenant_id"]) as db:
            tids = {r[0] for r in db.execute(text(f"SELECT DISTINCT tenant_id FROM {view}")).all()}
        assert tids <= {two_tenants["alpha"]["tenant_id"]}, view
