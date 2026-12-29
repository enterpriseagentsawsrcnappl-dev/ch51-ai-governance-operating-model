import pytest

from app.tools import AccessDenied, GateError, decide, evaluate_gate, quarter_of, quarterly_summary, register_use_case


def _reviewer(store, pid):
    return store.get("principal", pid)


def test_registration_needs_a_purpose_and_data_types(store):
    with pytest.raises(GateError):
        register_use_case(store, "owner-01", {"purpose": "", "data_types": [], "data_source": "synthetic"})


def test_owner_cannot_decide_their_own_use_case(store):
    own = register_use_case(store, "gov-01", {
        "purpose": "Summarise synthetic claim notes for handlers", "data_types": ["claim_text"], "data_source": "synthetic"})
    with pytest.raises(GateError) as e:
        decide(store, own["id"], "G1", _reviewer(store, "gov-01"), "approve", "")
    assert e.value.code == "conflict"


def test_wrong_reviewer_role_is_refused(store, use_case):
    with pytest.raises(AccessDenied):
        decide(store, use_case["id"], "G1", _reviewer(store, "privacy-01"), "approve", "")


def test_approval_is_refused_when_criteria_fail(store, use_case):
    uc = store.put("use_case", {**use_case, "data_types": ["health"], "data_source": "production"})
    with pytest.raises(GateError) as e:
        decide(store, uc["id"], "G2", _reviewer(store, "privacy-01"), "approve", "")
    assert e.value.code == "criteria_not_met"


def test_rejection_is_recorded_even_when_criteria_fail(store, use_case):
    uc = store.put("use_case", {**use_case, "data_types": ["health"], "data_source": "production"})
    rec = decide(store, uc["id"], "G2", _reviewer(store, "privacy-01"), "reject", "health data")
    assert rec["decision"] == "reject" and rec["reviewer"] == "privacy-01"


def test_criteria_cover_each_gate():
    assert {"C1.1", "C2.1", "C3.1", "C4.1"} <= {c["id"] for g in ("G1", "G2", "G3", "G4") for c in evaluate_gate(
        {"owner": "x", "purpose": "a purpose of twenty chars", "data_types": ["t"], "data_source": "synthetic",
         "risk_rating": "low"}, g)}


def test_quarter_is_derived_from_the_date():
    assert quarter_of("2026-02-14") == "2026Q1" and quarter_of("2026-12-29") == "2026Q4"


def test_quarterly_summary_counts_decisions(store, use_case):
    decide(store, use_case["id"], "G1", _reviewer(store, "gov-01"), "approve", "ok")
    summary = quarterly_summary(store, quarter_of(__import__("datetime").date.today().isoformat()))
    assert summary["decisions"] == 1 and summary["approved"] == 1 and summary["rows"][0]["reviewer"] == "gov-01"
