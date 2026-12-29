import asyncio

from app import mcp_server
from app.seed import seed
from app.store import MemoryStore


def _bind():
    s = MemoryStore()
    seed(s)
    mcp_server.bind_store(s)


def test_mcp_server_exposes_three_governance_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"usecase.register", "usecase.status", "gate.decide"}


def test_mcp_register_then_status_waits_for_a_reviewer():
    _bind()
    reg = asyncio.run(mcp_server.mcp.call_tool("usecase.register", {
        "principal_id": "owner-01", "purpose": "Summarise synthetic claim notes for handlers",
        "data_types": ["claim_text"], "data_source": "synthetic"}))
    assert "submitted" in str(reg)
    status = asyncio.run(mcp_server.mcp.call_tool("usecase.status", {"principal_id": "owner-01",
                                                                    "use_case_id": _last_id()}))
    assert "awaiting_reviewer" in str(status)


def _last_id():
    store = mcp_server._state["store"]
    return store.list("use_case")[-1]["id"]
