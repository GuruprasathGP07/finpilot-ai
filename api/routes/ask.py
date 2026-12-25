"""Shop-scoped agent endpoints: POST /ask, POST /decide, GET /runs."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import APIRouter, Depends, Query
from langgraph.types import Command
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.graph import build_agent_graph, open_postgres_checkpointer
from agents.nodes import BaseAgentLLM, GeminiAgentLLM
from api.auth.deps import require_active_user
from api.db.models import AgentRunRow, UserRow
from api.db.session import get_session_factory
from api.db.tenant import TenantRepository, get_tenant_repo
from api.errors import APIError
from api.schemas import (
    AgentRunOut,
    AskIn,
    AskOut,
    DecideIn,
    DecideOut,
    PaginatedResponse,
)
from api.settings import get_settings
from rag.answer import answer as rag_answer

router = APIRouter(tags=["agents"], dependencies=[Depends(require_active_user)])


def get_agent_llm() -> BaseAgentLLM:
    """Dependency returning the agent LLM (overridden in tests)."""
    return GeminiAgentLLM()


def get_rag_answer_fn() -> Callable[[str], dict[str, Any]]:
    """Dependency returning the shared read-only RAG answer function (overridden in tests)."""
    return rag_answer


def get_agent_db_url() -> str:
    """Dependency returning the database URL for the LangGraph Postgres checkpointer."""
    return get_settings().database_url


def get_agent_session_factory() -> Callable[[], Session]:
    """Dependency returning the SQLAlchemy session factory for graph data/problems nodes."""
    return get_session_factory()


@router.post("/ask", response_model=AskOut)
def ask_agent(
    payload: AskIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
    llm: BaseAgentLLM = Depends(get_agent_llm),
    rag_fn: Callable[[str], dict[str, Any]] = Depends(get_rag_answer_fn),
    db_url: str = Depends(get_agent_db_url),
    session_factory: Callable[[], Session] = Depends(get_agent_session_factory),
) -> AskOut:
    """Run the LangGraph workflow scoped to the authenticated user's shop."""
    thread_id = (payload.thread_id or "").strip() or f"thr-{uuid.uuid4().hex[:12]}"
    existing = repo.session.get(AgentRunRow, thread_id)
    if existing is not None:
        raise APIError(
            409,
            "thread_already_exists",
            f"Thread '{thread_id}' already exists. Use a new thread_id per question.",
        )

    with open_postgres_checkpointer(db_url) as checkpointer:
        graph = build_agent_graph(
            llm=llm,
            session_factory=session_factory,
            rag_answer_fn=rag_fn,
            checkpointer=checkpointer,
        )
        config = {"configurable": {"thread_id": thread_id}}
        result = graph.invoke(
            {"question": payload.question, "thread_id": thread_id, "shop_id": repo.shop_id},
            config=config,
        )

    route = str(result.get("route", "unclear"))
    report = str(result.get("report", ""))
    citations = list(result.get("citations") or [])
    flags = list(result.get("flags") or [])
    status = str(result.get("status", "pending_approval"))
    if "__interrupt__" in result:
        status = "pending_approval"

    stored_decision = status if status in ("refused", "unclear") else None
    run_row = AgentRunRow(
        thread_id=thread_id,
        shop_id=repo.shop_id,
        question=payload.question,
        route=route,
        report=report,
        citations=citations,
        flags=flags,
        decision=stored_decision,
        decided_at=None,
    )
    repo.session.add(run_row)
    repo.audit(user.id, "agent_ask", {"thread_id": thread_id, "route": route})
    repo.session.commit()

    return AskOut(
        thread_id=thread_id,
        route=route,  # type: ignore[arg-type]
        report=report,
        citations=citations,
        flags=flags,
        status=status,  # type: ignore[arg-type]
    )


@router.post("/decide", response_model=DecideOut)
def decide_agent_run(
    payload: DecideIn,
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
    llm: BaseAgentLLM = Depends(get_agent_llm),
    rag_fn: Callable[[str], dict[str, Any]] = Depends(get_rag_answer_fn),
    db_url: str = Depends(get_agent_db_url),
    session_factory: Callable[[], Session] = Depends(get_agent_session_factory),
) -> DecideOut:
    """Resume an interrupted LangGraph thread belonging to the user's shop (404 otherwise)."""
    row = repo.get_agent_run_or_404(payload.thread_id)
    if row.decision is not None:
        raise APIError(
            409,
            "already_decided",
            f"Thread '{payload.thread_id}' is already finalized ({row.decision}).",
        )

    with open_postgres_checkpointer(db_url) as checkpointer:
        graph = build_agent_graph(
            llm=llm,
            session_factory=session_factory,
            rag_answer_fn=rag_fn,
            checkpointer=checkpointer,
        )
        config = {"configurable": {"thread_id": payload.thread_id}}
        resumed = graph.invoke(Command(resume=payload.decision), config=config)

    final_status = str(
        resumed.get("status")
        or ("approved" if payload.decision == "approve" else "rejected")
    )
    row.decision = final_status
    row.decided_at = datetime.now(timezone.utc)
    repo.audit(
        user.id,
        f"agent_run_{final_status}",
        {"thread_id": payload.thread_id},
    )
    repo.session.commit()

    return DecideOut(
        thread_id=payload.thread_id,
        status=final_status,  # type: ignore[arg-type]
    )


@router.get("/runs", response_model=PaginatedResponse[AgentRunOut])
def list_agent_runs(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> PaginatedResponse[AgentRunOut]:
    """Return recent agent_runs strictly for the authenticated user's shop."""
    total = (
        repo.session.scalar(
            select(func.count())
            .select_from(AgentRunRow)
            .where(AgentRunRow.shop_id == repo.shop_id)
        )
        or 0
    )
    rows = repo.session.scalars(
        repo.select_agent_runs()
        .order_by(AgentRunRow.created_at.desc(), AgentRunRow.thread_id)
        .limit(limit)
        .offset(offset)
    ).all()
    items: list[AgentRunOut] = []
    for r in rows:
        status = (
            r.decision
            if r.decision in ("approved", "rejected", "refused", "unclear")
            else "pending_approval"
        )
        items.append(
            AgentRunOut(
                thread_id=r.thread_id,
                question=r.question,
                route=r.route,
                report=r.report,
                citations=list(r.citations or []),
                flags=list(r.flags or []),
                decision=r.decision,
                status=status,  # type: ignore[arg-type]
                created_at=r.created_at,
                decided_at=r.decided_at,
            )
        )
    return PaginatedResponse(items=items, total=int(total), limit=limit, offset=offset)
