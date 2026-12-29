from app.tools import decide


def _approve(store, uc_id, gate, pid):
    decide(store, uc_id, gate, store.get("principal", pid), "approve", "ok")


def test_draft_waits_at_the_first_gate_without_a_decision(assistant, use_case):
    r = assistant.advance(use_case["id"])
    assert r.status == "awaiting_reviewer" and r.gate_id == "G1"
    assert "no decision for G1" in r.trace


def test_approval_moves_the_graph_to_the_next_gate(store, assistant, use_case):
    _approve(store, use_case["id"], "G1", "gov-01")
    r = assistant.advance(use_case["id"])
    assert r.gate_id == "G2" and "approved G1" in r.trace


def test_rejection_ends_the_workflow(store, assistant, use_case):
    decide(store, use_case["id"], "G1", store.get("principal", "gov-01"), "reject", "not ready")
    assert assistant.advance(use_case["id"]).status == "rejected"
    assert assistant.advance(use_case["id"]).trace == ["terminal"]


def test_all_four_gates_approved_completes_the_workflow(store, assistant):
    from app.tools import register_use_case

    uc = register_use_case(store, "owner-01", {
        "purpose": "Summarise synthetic claim notes for handlers", "data_types": ["claim_text"],
        "data_source": "synthetic", "customer_affecting": True, "human_in_loop": True, "risk_rating": "medium"})
    _approve(store, uc["id"], "G1", "gov-01")
    _approve(store, uc["id"], "G2", "privacy-01")
    _approve(store, uc["id"], "G3", "risk-01")
    _approve(store, uc["id"], "G4", "gov-01")
    assert assistant.advance(uc["id"]).status == "approved"


def test_review_note_cites_the_criteria(assistant, store, use_case):
    assistant.advance(use_case["id"])
    note = store.get("review_note", f"{use_case['id']}-G1")
    assert note["criteria"] == ["C1.1", "C1.2"] and "[C1.1]" in note["text"]
