"""Role-based access control: the permission matrix (single source; docs/security/PERMISSIONS.md is generated)."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    OPS_MANAGER = "ops_manager"
    SALES_MANAGER = "sales_manager"
    ANALYST_ADMIN = "analyst_admin"


class Perm(StrEnum):
    VIEW_DASHBOARD = "view_dashboard"
    VIEW_SALES = "view_sales"
    VIEW_INVENTORY = "view_inventory"
    VIEW_FORECASTS = "view_forecasts"
    VIEW_CUSTOMERS = "view_customers"
    VIEW_SUPPLIERS = "view_suppliers"
    VIEW_ANOMALIES = "view_anomalies"
    VIEW_ACTIONS = "view_actions"
    DECIDE_ACTIONS = "decide_actions"
    UPLOAD_DATA = "upload_data"
    MANAGE_DOCUMENTS = "manage_documents"
    VIEW_DOCUMENTS = "view_documents"
    USE_COPILOT = "use_copilot"
    MANAGE_USERS = "manage_users"
    VIEW_AUDIT = "view_audit"
    RUN_JOBS = "run_jobs"


_ALL = set(Perm)
PERMISSIONS: dict[Role, frozenset[Perm]] = {
    # Owner/Director: sees everything, decides actions; user admin stays with analyst_admin + owner.
    Role.OWNER: frozenset(_ALL),
    # Operations Manager: inventory, supplier, order intelligence; decides operational actions.
    Role.OPS_MANAGER: frozenset(
        {
            Perm.VIEW_DASHBOARD,
            Perm.VIEW_SALES,
            Perm.VIEW_INVENTORY,
            Perm.VIEW_FORECASTS,
            Perm.VIEW_SUPPLIERS,
            Perm.VIEW_ANOMALIES,
            Perm.VIEW_ACTIONS,
            Perm.DECIDE_ACTIONS,
            Perm.VIEW_DOCUMENTS,
            Perm.USE_COPILOT,
        }
    ),
    # Sales/Account Manager: customer risk and follow-ups.
    Role.SALES_MANAGER: frozenset(
        {
            Perm.VIEW_DASHBOARD,
            Perm.VIEW_SALES,
            Perm.VIEW_CUSTOMERS,
            Perm.VIEW_FORECASTS,
            Perm.VIEW_ANOMALIES,
            Perm.VIEW_ACTIONS,
            Perm.DECIDE_ACTIONS,
            Perm.VIEW_DOCUMENTS,
            Perm.USE_COPILOT,
        }
    ),
    # Analyst/Admin: data imports, reports, users, permissions, audit; cannot approve business actions.
    Role.ANALYST_ADMIN: frozenset(
        {
            Perm.VIEW_DASHBOARD,
            Perm.VIEW_SALES,
            Perm.VIEW_INVENTORY,
            Perm.VIEW_FORECASTS,
            Perm.VIEW_CUSTOMERS,
            Perm.VIEW_SUPPLIERS,
            Perm.VIEW_ANOMALIES,
            Perm.VIEW_ACTIONS,
            Perm.UPLOAD_DATA,
            Perm.MANAGE_DOCUMENTS,
            Perm.VIEW_DOCUMENTS,
            Perm.USE_COPILOT,
            Perm.MANAGE_USERS,
            Perm.VIEW_AUDIT,
            Perm.RUN_JOBS,
        }
    ),
}

# Which action kinds each role may decide (owner: all).
ACTION_KIND_DECIDERS: dict[str, frozenset[Role]] = {
    "stockout": frozenset({Role.OWNER, Role.OPS_MANAGER}),
    "excess_stock": frozenset({Role.OWNER, Role.OPS_MANAGER}),
    "supplier_delay": frozenset({Role.OWNER, Role.OPS_MANAGER}),
    "churn": frozenset({Role.OWNER, Role.SALES_MANAGER}),
    "anomaly": frozenset({Role.OWNER, Role.OPS_MANAGER, Role.SALES_MANAGER}),
}


def has_perm(role: str, perm: Perm) -> bool:
    try:
        return perm in PERMISSIONS[Role(role)]
    except ValueError:
        return False


def can_decide(role: str, action_kind: str) -> bool:
    try:
        return Role(role) in ACTION_KIND_DECIDERS.get(action_kind, frozenset({Role.OWNER}))
    except ValueError:
        return False
