"""LangGraph state schema and structured router output models for Stage 6."""

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

RouteName = Literal["data", "problems", "gst", "unclear"]


class RouterDecision(BaseModel):
    """Structured output returned by the router LLM."""

    route: RouteName
    supplier_name: str | None = Field(
        default=None,
        description="Optional supplier name mentioned in the user question.",
    )


class AgentState(TypedDict, total=False):
    """State passed across the FinPilot LangGraph workflow."""

    question: str
    thread_id: str
    shop_id: int
    route: RouteName
    supplier_name: str | None
    evidence: dict[str, Any]
    citations: list[dict[str, Any]]
    flags: list[str]
    report: str
    status: Literal["pending_approval", "refused", "unclear", "approved", "rejected"]
    decision: Literal["approve", "reject"] | None
