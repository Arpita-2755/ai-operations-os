"""AI Copilot API (Outcome O3): grounded answers via allowlisted tools + RAG, with trace and citations."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.deps import require, tenant_db
from app.limiter import limiter
from app.models import CopilotMessage
from app.rbac import PERMISSIONS, Perm, Role
from app.security import Principal

router = APIRouter(prefix="/copilot", tags=["copilot"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=8)
    mode: Literal["auto", "fallback"] = "auto"


class AskOut(BaseModel):
    id: uuid.UUID
    answer: str
    mode: str
    refused: bool
    tool_calls: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    latency_ms: int
    model: str | None
    fallback_reason: str | None


@router.get("/status")
def status(_: Principal = Depends(require(Perm.USE_COPILOT))) -> dict[str, Any]:
    from copilot.llm import llm_enabled
    from copilot.rag import embeddings_available

    s = get_settings()
    llm = llm_enabled()
    return {
        "mode": "llm" if llm else "fallback",
        "llm_available": llm,
        "model": s.llm_model if llm else None,
        "retrieval_mode": "hybrid" if embeddings_available() else "keyword",
        "tools": [
            "get_sales",
            "get_inventory",
            "get_customer_risk",
            "forecast_demand",
            "get_supplier_risk",
            "get_anomalies",
            "get_action_items",
            "generate_report",
            "search_documents",
        ],
    }


@router.post("/ask", response_model=AskOut)
@limiter.limit("20/minute")
def ask(
    request: Request,
    body: AskIn,
    principal: Principal = Depends(require(Perm.USE_COPILOT)),
    db: Session = Depends(tenant_db),
) -> AskOut:
    from copilot.orchestrator import ask as run
    from copilot.tools import ToolContext

    perms = {p.value for p in PERMISSIONS[Role(principal.role)]}
    ctx = ToolContext(
        db=db, role=principal.role, permissions=perms
    )  # tenant fixed by the session, never by input
    res = run(ctx, body.question, mode=body.mode, history=[t.model_dump() for t in body.history])
    msg = CopilotMessage(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        question=body.question,
        answer=res.answer,
        mode=res.mode,
        tool_calls=res.tool_calls,
        citations=res.citations,
        latency_ms=res.latency_ms,
    )
    db.add(msg)
    db.flush()
    audit(
        db,
        principal,
        "copilot.ask",
        entity_type="copilot_message",
        entity_id=str(msg.id),
        request=request,
        details={"mode": res.mode, "tools": [c["name"] for c in res.tool_calls], "refused": res.refused},
    )
    return AskOut(
        id=msg.id,
        answer=res.answer,
        mode=res.mode,
        refused=res.refused,
        tool_calls=res.tool_calls,
        citations=res.citations,
        latency_ms=res.latency_ms,
        model=res.model,
        fallback_reason=res.fallback_reason,
    )


@router.get("/history")
def history(
    limit: int = 20,
    principal: Principal = Depends(require(Perm.USE_COPILOT)),
    db: Session = Depends(tenant_db),
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(CopilotMessage)
        .where(CopilotMessage.user_id == principal.user_id)
        .order_by(CopilotMessage.created_at.desc())
        .limit(min(limit, 100))
    ).scalars()
    return [
        {
            "id": m.id,
            "question": m.question,
            "answer": m.answer,
            "mode": m.mode,
            "created_at": m.created_at,
            "feedback": m.feedback,
        }
        for m in rows
    ]


class FeedbackIn(BaseModel):
    feedback: Literal["up", "down"]


@router.post("/{message_id}/feedback", status_code=204)
def feedback(
    message_id: uuid.UUID,
    body: FeedbackIn,
    principal: Principal = Depends(require(Perm.USE_COPILOT)),
    db: Session = Depends(tenant_db),
) -> None:
    m = db.get(CopilotMessage, message_id)
    if m is None or m.user_id != principal.user_id:
        raise HTTPException(404, "Message not found")
    m.feedback = body.feedback  # stored as a future evaluation / training signal
