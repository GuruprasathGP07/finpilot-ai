"""LangGraph workflow builder and PostgresSaver checkpointer setup."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from agents.nodes import (
    BaseAgentLLM,
    approval_node,
    make_data_node,
    make_gst_node,
    make_problems_node,
    make_report_node,
    make_router_node,
    unclear_node,
)
from agents.state import AgentState, RouteName


def sqlalchemy_url_to_psycopg_conninfo(database_url: str) -> str:
    """Convert SQLAlchemy postgresql+psycopg:// URL into a psycopg conninfo string."""
    url = make_url(database_url)
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def setup_checkpointer_tables(database_url: str) -> None:
    """Create LangGraph PostgresSaver checkpoint tables if they do not exist."""
    conninfo = sqlalchemy_url_to_psycopg_conninfo(database_url)
    with PostgresSaver.from_conn_string(conninfo) as saver:
        saver.setup()


@contextmanager
def open_postgres_checkpointer(database_url: str) -> Iterator[PostgresSaver]:
    """Open a PostgresSaver context bound to the given PostgreSQL database URL."""
    conninfo = sqlalchemy_url_to_psycopg_conninfo(database_url)
    with PostgresSaver.from_conn_string(conninfo) as saver:
        yield saver


def _route_selector(state: AgentState) -> RouteName:
    route = state.get("route", "unclear")
    if route in ("data", "problems", "gst", "unclear"):
        return route
    return "unclear"


def build_agent_graph(
    llm: BaseAgentLLM,
    session_factory: Callable[[], Session],
    rag_answer_fn: Callable[[str], dict[str, Any]],
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> Any:
    """Compile the FinPilot LangGraph: START -> router -> branch -> report -> approval -> END."""
    builder: StateGraph[AgentState] = StateGraph(AgentState)

    builder.add_node("router", make_router_node(llm))
    builder.add_node("data", make_data_node(session_factory))
    builder.add_node("problems", make_problems_node(session_factory))
    builder.add_node("gst", make_gst_node(rag_answer_fn))
    builder.add_node("unclear", unclear_node)
    builder.add_node("report", make_report_node(llm))
    builder.add_node("approval", approval_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        _route_selector,
        {
            "data": "data",
            "problems": "problems",
            "gst": "gst",
            "unclear": "unclear",
        },
    )
    builder.add_edge("data", "report")
    builder.add_edge("problems", "report")
    builder.add_edge("gst", "report")
    builder.add_edge("unclear", "report")
    builder.add_edge("report", "approval")
    builder.add_edge("approval", END)

    return builder.compile(checkpointer=checkpointer)
