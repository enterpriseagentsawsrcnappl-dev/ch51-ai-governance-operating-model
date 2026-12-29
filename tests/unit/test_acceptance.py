"""PRD-CH51 acceptance criteria that run offline."""

import time

from app.tools import CRITERIA, decide, quarterly_summary, quarter_of
from datetime import date


def test_use_case_cannot_pass_a_gate_without_a_reviewer_decision(assistant, store, use_case):
    for _ in range(3):
        assistant.advance(use_case["id"])
    stored = store.get("use_case", use_case["id"])
    assert stored["current_gate"] == 0 and stored["status"] == "awaiting_reviewer"


def test_each_review_note_cites_the_criteria(assistant, store, use_case):
    decide(store, use_case["id"], "G1", store.get("principal", "gov-01"), "approve", "ok")
    assistant.advance(use_case["id"])
    for note in store.list("review_note"):
        assert note["criteria"] and all(cid in {c[0] for g in CRITERIA.values() for c in g} for cid in note["criteria"])


def test_owners_and_reviewers_are_recorded_for_every_decision(store, use_case):
    rec = decide(store, use_case["id"], "G1", store.get("principal", "gov-01"), "approve", "ok")
    assert rec["owner"] == "owner-01" and rec["reviewer"] == "gov-01" and rec["decided_on"]


def test_quarterly_summary_generates_in_under_a_minute(store, use_case):
    started = time.monotonic()
    summary = quarterly_summary(store, quarter_of(date.today().isoformat()))
    assert summary["decisions"] >= 0 and time.monotonic() - started < 60
