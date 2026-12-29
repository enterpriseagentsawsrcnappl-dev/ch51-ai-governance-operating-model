"""MCP server exposing the governance tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
The caller is identified by `principal_id`, set by the MCP host from its verified session.
A decision tool records a named reviewer's decision; the model never decides a gate.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as gov_tools
from app.agent import ReviewAssistant
from app.config import get_settings
from app.llm import build_drafter
from app.store import Store, build_store

mcp = FastMCP("ai-governance")
_state: dict[str, Any] = {}


def bind_store(store: Store) -> None:
    _state.update(store=store, assistant=ReviewAssistant(store, build_drafter(get_settings())))


def _ensure() -> None:
    if "store" not in _state:
        bind_store(build_store(get_settings().database_url))


@mcp.tool(name="usecase.register")
def usecase_register(principal_id: str, purpose: str, data_types: list[str], data_source: str,
                     customer_affecting: bool = False, human_in_loop: bool = False,
                     risk_rating: str = "medium") -> dict[str, Any]:
    """Register an AI use case with owner, purpose and data types. Use-case owner role."""
    _ensure()
    gov_tools.authorize(_state["store"], principal_id, gov_tools.ROLES_SUBMIT)
    return gov_tools.register_use_case(_state["store"], principal_id, {
        "purpose": purpose, "data_types": data_types, "data_source": data_source,
        "customer_affecting": customer_affecting, "human_in_loop": human_in_loop, "risk_rating": risk_rating})


@mcp.tool(name="usecase.status")
def usecase_status(principal_id: str, use_case_id: str) -> dict[str, Any]:
    """Run the review workflow to the next decision point and return the status and draft note."""
    _ensure()
    gov_tools.authorize(_state["store"], principal_id, gov_tools.ROLES_SUBMIT | gov_tools.ROLES_REVIEW)
    r = _state["assistant"].advance(use_case_id)
    return {"status": r.status, "gate_id": r.gate_id, "note": r.note}


@mcp.tool(name="gate.decide")
def gate_decide(principal_id: str, use_case_id: str, gate_id: str, decision: str, comment: str = "") -> dict[str, Any]:
    """Record a named reviewer's approve or reject for a gate. The reviewer's role must match the gate."""
    _ensure()
    reviewer = gov_tools.authorize(_state["store"], principal_id, gov_tools.ROLES_REVIEW)
    if decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")
    return gov_tools.decide(_state["store"], use_case_id, gate_id, reviewer, decision, comment)


if __name__ == "__main__":
    mcp.run()
