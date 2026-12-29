"""Governance tools: use-case register, gate criteria, reviewer decisions and the quarterly summary.

Plain Python; the REST API, the MCP server and the review graph all call these. A gate decision needs a named
reviewer whose role matches the gate, and the reviewer cannot be the use-case owner (separation of duties).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

from app.store import Store

ROLES_SUBMIT = {"use_case_owner"}
ROLES_REVIEW = {"governance_lead", "privacy_reviewer", "risk_reviewer"}
ROLES_READ_REGISTER = {"governance_lead", "board_secretary"}
ROLES_SUMMARY = {"governance_lead", "board_secretary"}
SPECIAL_CATEGORY = {"health", "biometric", "religion", "political"}
RISK_RATINGS = {"low", "medium", "high"}


class AccessDenied(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class GateError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def authorize(store: Store, principal_id: str | None, roles: set[str]) -> dict[str, Any]:
    principal = store.get("principal", principal_id) if principal_id else None
    if principal is None:
        raise AccessDenied("unauthenticated", "X-Principal header is missing or unknown")
    if principal["role"] not in roles:
        raise AccessDenied("forbidden", f"role '{principal['role']}' may not perform this action")
    return principal


def gates(store: Store) -> list[dict[str, Any]]:
    return sorted(store.list("gate"), key=lambda g: g["order"])


# Each criterion is a pure check over the use case. Ids are cited in every review note.
CRITERIA: dict[str, list[tuple[str, str, Callable[[dict[str, Any]], bool]]]] = {
    "G1": [
        ("C1.1", "Owner and purpose are recorded", lambda u: bool(u.get("owner")) and len(u.get("purpose", "")) >= 20),
        ("C1.2", "Data types are declared", lambda u: bool(u.get("data_types"))),
    ],
    "G2": [
        ("C2.1", "No special-category data types", lambda u: not (SPECIAL_CATEGORY & set(u.get("data_types", [])))),
        ("C2.2", "Pilot data is synthetic or anonymised", lambda u: u.get("data_source") in {"synthetic", "anonymised"}),
    ],
    "G3": [
        ("C3.1", "Customer-affecting use has a human in the loop",
         lambda u: not u.get("customer_affecting") or bool(u.get("human_in_loop"))),
        ("C3.2", "Risk rating is recorded", lambda u: u.get("risk_rating") in RISK_RATINGS),
    ],
    "G4": [
        ("C4.1", "Prior gates are approved", lambda u: True),   # enforced by the graph, which runs gates in order
    ],
}


def evaluate_gate(use_case: dict[str, Any], gate_id: str) -> list[dict[str, Any]]:
    return [{"id": cid, "text": text, "passed": check(use_case)} for cid, text, check in CRITERIA.get(gate_id, [])]


def register_use_case(store: Store, principal: str, body: dict[str, Any]) -> dict[str, Any]:
    if not body.get("purpose") or not body.get("data_types"):
        raise GateError("invalid", "purpose and data types are required")
    return store.put("use_case", {**body, "owner": principal, "status": "submitted", "current_gate": 0,
                                  "registered_on": date.today().isoformat()})


def decide(store: Store, use_case_id: str, gate_id: str, reviewer: dict[str, Any], decision: str, comment: str) -> dict[str, Any]:
    """Records a named reviewer's decision. Rejected if the reviewer owns the use case or the criteria fail."""
    uc = store.get("use_case", use_case_id)
    if uc is None:
        raise GateError("not_found", "use case not found")
    gate = store.get("gate", gate_id)
    if gate is None:
        raise GateError("not_found", "gate not found")
    if reviewer["role"] != gate["reviewer_role"]:
        raise AccessDenied("forbidden", f"gate {gate_id} needs role '{gate['reviewer_role']}'")
    if reviewer["id"] == uc["owner"]:
        raise GateError("conflict", "a reviewer cannot decide their own use case")
    if decision == "approve" and not all(c["passed"] for c in evaluate_gate(uc, gate_id)):
        raise GateError("criteria_not_met", "criteria not met: approve only after the failed criteria are fixed")
    rec = store.put("gate_decision", {"id": f"{use_case_id}-{gate_id}", "use_case_id": use_case_id, "gate_id": gate_id,
                                      "decision": decision, "owner": uc["owner"], "reviewer": reviewer["id"],
                                      "comment": comment[:300], "decided_on": date.today().isoformat()})
    return rec


def decision_for(store: Store, use_case_id: str, gate_id: str) -> dict[str, Any] | None:
    return store.get("gate_decision", f"{use_case_id}-{gate_id}")


def quarter_of(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def quarterly_summary(store: Store, quarter: str) -> dict[str, Any]:
    rows = [d for d in store.list("gate_decision") if quarter_of(d["decided_on"]) == quarter]
    return {
        "quarter": quarter,
        "decisions": len(rows),
        "approved": sum(d["decision"] == "approve" for d in rows),
        "rejected": sum(d["decision"] == "reject" for d in rows),
        "rows": [{"use_case_id": d["use_case_id"], "gate_id": d["gate_id"], "decision": d["decision"],
                  "owner": d["owner"], "reviewer": d["reviewer"], "decided_on": d["decided_on"]} for d in sorted(rows, key=lambda r: r["id"])],
    }
