OWNER = {"X-Principal": "owner-01"}
GOV = {"X-Principal": "gov-01"}
PRIVACY = {"X-Principal": "privacy-01"}
BOARD = {"X-Principal": "board-01"}
BODY = {"purpose": "Summarise synthetic claim notes for handlers", "data_types": ["claim_text"],
        "data_source": "synthetic", "customer_affecting": False, "human_in_loop": False, "risk_rating": "medium"}


def test_health_live(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_owner_registers_a_use_case(client):
    r = client.post("/v1/use-cases", json=BODY, headers=OWNER)
    assert r.status_code == 201 and r.json()["status"] == "submitted"


def test_short_purpose_is_a_validation_error(client):
    assert client.post("/v1/use-cases", json={**BODY, "purpose": "too short"}, headers=OWNER).status_code == 422


def test_board_cannot_register_but_can_read_the_register(client):
    assert client.post("/v1/use-cases", json=BODY, headers=BOARD).status_code == 403
    assert client.get("/v1/use-cases", headers=BOARD).status_code == 200


def test_privacy_reviewer_cannot_decide_gate_one(client):
    uc = client.post("/v1/use-cases", json=BODY, headers=OWNER).json()
    r = client.post(f"/v1/use-cases/{uc['id']}/decisions", json={"gate_id": "G1", "decision": "approve"}, headers=PRIVACY)
    assert r.status_code == 403


def test_owner_cannot_decide_their_own_case_and_the_gate_moves_only_on_a_decision(client):
    uc = client.post("/v1/use-cases", json=BODY, headers=OWNER).json()
    assert client.post(f"/v1/use-cases/{uc['id']}/decisions", json={"gate_id": "G1", "decision": "approve"}, headers=OWNER).status_code == 403
    before = client.post(f"/v1/use-cases/{uc['id']}/advance", headers=OWNER).json()
    assert before["gate_id"] == "G1" and before["status"] == "awaiting_reviewer"
    decided = client.post(f"/v1/use-cases/{uc['id']}/decisions", json={"gate_id": "G1", "decision": "approve", "comment": "ok"}, headers=GOV)
    assert decided.status_code == 201 and decided.json()["reviewer"] == "gov-01"
    after = client.post(f"/v1/use-cases/{uc['id']}/advance", headers=OWNER).json()
    assert after["gate_id"] == "G2"


def test_failing_criteria_block_approval_with_409(client):
    body = {**BODY, "data_types": ["health"], "data_source": "production"}
    uc = client.post("/v1/use-cases", json=body, headers=OWNER).json()
    client.post(f"/v1/use-cases/{uc['id']}/decisions", json={"gate_id": "G1", "decision": "approve"}, headers=GOV)
    r = client.post(f"/v1/use-cases/{uc['id']}/decisions", json={"gate_id": "G2", "decision": "approve"}, headers=PRIVACY)
    assert r.status_code == 409 and r.json()["code"] == "criteria_not_met"


def test_quarterly_summary_is_for_governance_and_board_only(client):
    assert client.get("/v1/summaries/quarterly", headers=OWNER).status_code == 403
    r = client.get("/v1/summaries/quarterly", headers=BOARD)
    assert r.status_code == 200 and "decisions" in r.json()


def test_owner_sees_only_their_own_use_cases(client):
    client.post("/v1/use-cases", json=BODY, headers=OWNER)
    rows = client.get("/v1/use-cases", headers=OWNER).json()
    assert rows and all(r["owner"] == "owner-01" for r in rows)


def test_openapi_documents_every_route(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/use-cases", "/v1/use-cases/{use_case_id}/advance", "/v1/use-cases/{use_case_id}/decisions",
                 "/v1/summaries/quarterly", "/v1/gates"):
        assert path in spec["paths"]
        assert "summary" in next(iter(spec["paths"][path].values()))
