import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import ReviewAssistant
from app.llm import OfflineDrafter
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def assistant(store):
    return ReviewAssistant(store, OfflineDrafter())


@pytest.fixture
def use_case(store):
    from app.tools import register_use_case

    return register_use_case(store, "owner-01", {
        "purpose": "Summarise synthetic claim notes for handlers", "data_types": ["claim_text"],
        "data_source": "synthetic", "customer_affecting": False, "human_in_loop": False, "risk_rating": "medium"})


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c
