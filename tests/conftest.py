"""Shared fixtures. DB tests run against an isolated test database (never the demo/prod database):

- CI: DATABASE_URL_TEST points at the pgvector service container.
- Local dev machine: DATABASE_URL_TEST_LOCAL (Neon `aiops_test` via scripts/neon_ws_bridge.py).
If neither is set, tests marked `db` are skipped.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEST_DB = os.environ.get("DATABASE_URL_TEST") or os.environ.get("DATABASE_URL_TEST_LOCAL")
if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB  # must be set before app modules read settings
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("LLM_MODE", "fallback")
os.environ.setdefault("RATE_LIMIT_LOGIN", "1000/minute")
os.environ.setdefault("RATE_LIMIT_DEFAULT", "10000/minute")

PASSWORD = "Test-Passw0rd!"  # noqa: S105 - synthetic test credential


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_DB:
        return
    skip = pytest.mark.skip(reason="no DATABASE_URL_TEST / DATABASE_URL_TEST_LOCAL configured")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    assert TEST_DB
    from sqlalchemy import create_engine, text

    eng = create_engine(TEST_DB.replace("postgresql://", "postgresql+psycopg://", 1))
    with eng.begin() as c:
        has = c.execute(text("SELECT to_regclass('public.alembic_version')")).scalar()
    if not has:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT / "apps/api", check=True,
                       env={**os.environ, "DATABASE_URL": TEST_DB})
    with eng.begin() as c:  # clean slate (TRUNCATE does not fire the audit row trigger)
        c.execute(text("TRUNCATE tenants CASCADE"))
    eng.dispose()
    yield TEST_DB


@pytest.fixture(scope="session")
def two_tenants(migrated_db: str) -> dict[str, dict[str, object]]:
    from app.provisioning import UserSpec, create_tenant, create_users
    from app.rbac import Role

    out: dict[str, dict[str, object]] = {}
    for slug in ("alpha", "beta"):
        tid = create_tenant(f"Tenant {slug.title()} (synthetic test)", f"test-{slug}")
        users = [UserSpec(f"{r.value}@{slug}.example.com", f"{r.value} {slug}", r, PASSWORD) for r in Role]
        out[slug] = {"tenant_id": tid, "users": create_users(tid, users)}
    return out


@pytest.fixture(scope="session")
def client(migrated_db: str):  # noqa: ANN201
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


def login(client, email: str, password: str = PASSWORD) -> dict[str, str]:  # noqa: ANN001
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def auth_headers(client, email: str) -> dict[str, str]:  # noqa: ANN001
    return {"Authorization": f"Bearer {login(client, email)['access_token']}"}
