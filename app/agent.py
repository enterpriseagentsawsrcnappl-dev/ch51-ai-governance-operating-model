"""Review assistant as a LangGraph workflow: one gate at a time, each gated on a named reviewer's decision.

Graph: draft (check criteria, write a review note that cites criterion ids) -> check_decision (read the recorded
reviewer decision) -> advance to the next gate, or stop. The graph never moves past a gate without a decision
record, and it never writes a decision: the draft is for the reviewer, who decides.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.llm import Drafter
from app.store import Store
from app.tools import decision_for, evaluate_gate, gates


class GateState(TypedDict, total=False):
    use_case_id: str
    gate_index: int
    status: str
    note: str
    findings: list[dict[str, Any]]
    trace: list[str]


@dataclass
class AdvanceResult:
    use_case_id: str
    status: str
    gate_id: str | None
    note: str
    findings: list[dict[str, Any]]
    trace: list[str] = field(default_factory=list)


class ReviewAssistant:
    def __init__(self, store: Store, drafter: Drafter) -> None:
        self._store = store
        self._drafter = drafter
        self._graph = self._build()

    def _build(self):
        store, drafter = self._store, self._drafter

        def draft(state: GateState) -> GateState:
            uc = store.get("use_case", state["use_case_id"])
            gate = gates(store)[state["gate_index"]]
            findings = evaluate_gate(uc, gate["id"])
            lines = [f"[{f['id']}] {f['text']}: {'met' if f['passed'] else 'not met'}." for f in findings]
            note = drafter.draft(gate["name"], lines)
            store.put("review_note", {"id": f"{uc['id']}-{gate['id']}", "use_case_id": uc["id"], "gate_id": gate["id"],
                                      "text": note, "criteria": [f["id"] for f in findings],
                                      "all_passed": all(f["passed"] for f in findings)})
            return {"note": note, "findings": findings, "status": "drafted",
                    "trace": state.get("trace", []) + [f"drafted:{gate['id']}"]}

        def check_decision(state: GateState) -> GateState:
            gate = gates(store)[state["gate_index"]]
            decision = decision_for(store, state["use_case_id"], gate["id"])
            trace = state.get("trace", [])
            if decision is None:
                return {"status": "awaiting_reviewer", "trace": trace + [f"no decision for {gate['id']}"]}
            if decision["decision"] == "reject":
                return {"status": "rejected", "trace": trace + [f"rejected at {gate['id']}"]}
            nxt = state["gate_index"] + 1
            if nxt >= len(gates(store)):
                return {"status": "approved", "trace": trace + ["all gates approved"]}
            return {"gate_index": nxt, "status": "advanced", "trace": trace + [f"approved {gate['id']}"]}

        def route(state: GateState) -> str:
            return "draft" if state["status"] == "advanced" else END

        builder = StateGraph(GateState)
        builder.add_node("draft", draft)
        builder.add_node("check_decision", check_decision)
        builder.add_edge(START, "draft")
        builder.add_edge("draft", "check_decision")
        builder.add_conditional_edges("check_decision", route, {"draft": "draft", END: END})
        return builder.compile()

    def advance(self, use_case_id: str) -> AdvanceResult:
        uc = self._store.get("use_case", use_case_id)
        if uc is None:
            raise KeyError(use_case_id)
        if uc["status"] in {"approved", "rejected"}:
            return AdvanceResult(use_case_id, uc["status"], None, "", [], ["terminal"])
        final = self._graph.invoke({"use_case_id": use_case_id, "gate_index": uc["current_gate"], "trace": []})
        self._store.put("use_case", {**uc, "status": final["status"], "current_gate": final["gate_index"]})
        gate = gates(self._store)[final["gate_index"]]["id"]
        return AdvanceResult(use_case_id, final["status"], gate, final.get("note", ""), final.get("findings", []),
                             final.get("trace", []))
