"""Action Center (Outcome O4, Module M8): prioritised, explained recommendations with human approval + audit trail."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.deps import require, tenant_db
from app.models import ActionItem
from app.rbac import ACTION_KIND_DECIDERS, Perm, Role, can_decide
from app.security import Principal

router = APIRouter(prefix="/actions", tags=["actions"])

ROLE_KINDS: dict[str, set[str] | None] = {
    Role.OWNER.value: None,  # all kinds
    Role.ANALYST_ADMIN.value: None,
    Role.OPS_MANAGER.value: {"stockout", "excess_stock", "supplier_delay", "anomaly"},
    Role.SALES_MANAGER.value: {"churn", "anomaly"},
}


class ActionOut(BaseModel):
    id: uuid.UUID
    kind: str
    entity_type: str
    entity_id: str
    entity_label: str
    title: str
    why: str
    factors: list[Any] | None
    expected_impact: str | None
    impact_value: float | None
    recommendation: str
    priority: float
    confidence: float | None
    consequential: bool
    status: str
    snoozed_until: datetime | None
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str | None
    model_version: str | None
    data_timestamp: datetime | None
    created_at: datetime
    can_decide: bool = False


class Decision(BaseModel):
    decision: Literal["approve", "reject", "snooze"]
    note: str | None = Field(None, max_length=500)
    snooze_days: int = Field(7, ge=1, le=60)


def _visible(principal: Principal):
    kinds = ROLE_KINDS.get(principal.role)
    q = select(ActionItem)
    return q if kinds is None else q.where(ActionItem.kind.in_(kinds))


def _out(a: ActionItem, principal: Principal) -> ActionOut:
    o = ActionOut.model_validate(a, from_attributes=True)
    o.can_decide = can_decide(principal.role, a.kind) and a.status in ("open", "snoozed")
    return o


@router.get("", response_model=list[ActionOut])
def list_actions(
    status: str = Query("open", pattern="^(open|approved|rejected|snoozed|all)$"),
    kind: str | None = None,
    limit: int = Query(100, le=500),
    principal: Principal = Depends(require(Perm.VIEW_ACTIONS)),
    db: Session = Depends(tenant_db),
) -> list[ActionOut]:
    q = _visible(principal)
    now = datetime.now(UTC)
    if status == "open":  # snoozed items whose snooze expired come back as open
        q = q.where(
            (ActionItem.status == "open")
            | ((ActionItem.status == "snoozed") & (ActionItem.snoozed_until <= now))
        )
    elif status != "all":
        q = q.where(ActionItem.status == status)
    if kind:
        q = q.where(ActionItem.kind == kind)
    rows = db.execute(q.order_by(ActionItem.priority.desc()).limit(limit)).scalars().all()
    return [_out(a, principal) for a in rows]


@router.get("/summary")
def summary(
    principal: Principal = Depends(require(Perm.VIEW_ACTIONS)), db: Session = Depends(tenant_db)
) -> dict[str, Any]:
    kinds = ROLE_KINDS.get(principal.role)
    q = select(ActionItem.kind, ActionItem.status, func.count()).group_by(ActionItem.kind, ActionItem.status)
    if kinds is not None:
        q = q.where(ActionItem.kind.in_(kinds))
    out: dict[str, dict[str, int]] = {}
    for k, s, n in db.execute(q).all():
        out.setdefault(k, {})[s] = n
    return {
        "by_kind": out,
        "deciders": {k: sorted(r.value for r in v) for k, v in ACTION_KIND_DECIDERS.items()},
    }


@router.post("/{action_id}/decision", response_model=ActionOut)
def decide(
    action_id: uuid.UUID,
    body: Decision,
    request: Request,
    principal: Principal = Depends(require(Perm.DECIDE_ACTIONS)),
    db: Session = Depends(tenant_db),
) -> ActionOut:
    a = db.get(ActionItem, action_id)  # RLS: other tenants' actions are invisible -> 404
    if a is None:
        raise HTTPException(404, "Action not found")
    if not can_decide(principal.role, a.kind):
        raise HTTPException(403, f"Role '{principal.role}' cannot decide '{a.kind}' actions")
    if a.status not in ("open", "snoozed"):
        raise HTTPException(409, f"Action already {a.status}")
    before = a.status
    now = datetime.now(UTC)
    a.status = {"approve": "approved", "reject": "rejected", "snooze": "snoozed"}[body.decision]
    a.decided_by, a.decided_at, a.decision_note = principal.user_id, now, body.note
    a.snoozed_until = now + timedelta(days=body.snooze_days) if body.decision == "snooze" else None
    audit(
        db,
        principal,
        f"action.{body.decision}",
        entity_type="action_item",
        entity_id=str(a.id),
        request=request,
        details={
            "kind": a.kind,
            "entity": a.entity_id,
            "title": a.title,
            "from": before,
            "to": a.status,
            "note": body.note,
            "priority": a.priority,
            "model_version": a.model_version,
        },
    )
    db.flush()
    return _out(a, principal)
