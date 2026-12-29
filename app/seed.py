"""Demo data: synthetic principals and the four review gates. No real use cases or personal data."""

from __future__ import annotations

from app.store import Store

PRINCIPALS = [
    {"id": "owner-01", "role": "use_case_owner", "name": "Synthetic use-case owner"},
    {"id": "gov-01", "role": "governance_lead", "name": "Synthetic governance lead"},
    {"id": "privacy-01", "role": "privacy_reviewer", "name": "Synthetic privacy reviewer"},
    {"id": "risk-01", "role": "risk_reviewer", "name": "Synthetic risk reviewer"},
    {"id": "board-01", "role": "board_secretary", "name": "Synthetic board secretary"},
]

GATES = [
    {"id": "G1", "order": 1, "name": "Intake and purpose", "reviewer_role": "governance_lead"},
    {"id": "G2", "order": 2, "name": "Data privacy", "reviewer_role": "privacy_reviewer"},
    {"id": "G3", "order": 3, "name": "Risk and fairness", "reviewer_role": "risk_reviewer"},
    {"id": "G4", "order": 4, "name": "Board approval", "reviewer_role": "governance_lead"},
]


def seed(store: Store) -> None:
    if store.list("principal"):
        return
    for p in PRINCIPALS:
        store.put("principal", p)
    for g in GATES:
        store.put("gate", g)
