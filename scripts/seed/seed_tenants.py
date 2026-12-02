"""Create the demo tenant and the second (isolation-proof) tenant with one SYNTHETIC demo login per role.

Demo credentials are public by design (synthetic data only) and are listed in README.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/api"))

from app.provisioning import UserSpec, create_tenant, create_users
from app.rbac import Role

DEMO_PASSWORD = "Demo@2026!"  # noqa: S105 - documented public demo credential (synthetic tenant)
TENANTS = {
    "demo": ("Shakti Industrial Supplies (DEMO - synthetic data)", "Industrial distribution"),
    "second": ("Northwind Packaging Co. (SECOND TENANT - synthetic data)", "Packaging"),
}
NAMES = {
    Role.OWNER: "Demo Owner",
    Role.OPS_MANAGER: "Demo Ops Manager",
    Role.SALES_MANAGER: "Demo Sales Manager",
    Role.ANALYST_ADMIN: "Demo Analyst Admin",
}


def main() -> dict[str, object]:
    out: dict[str, object] = {}
    for slug, (name, industry) in TENANTS.items():
        tid = create_tenant(name, slug, industry=industry, is_demo=True)
        users = [
            UserSpec(f"{r.value}@{slug}.aiops-demo.com", f"{NAMES[r]} ({slug})", r, DEMO_PASSWORD)
            for r in Role
        ]
        create_users(tid, users)
        out[slug] = tid
        print(f"tenant {slug}: {len(users)} demo users")
    return out


if __name__ == "__main__":
    main()
