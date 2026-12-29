"""HTTP API for the AI governance workspace. Swagger UI at /docs, OpenAPI at /openapi.json.

Callers identify themselves with the X-Principal header set by the gateway; roles decide access.
A gate moves only on a recorded reviewer decision. PRD: PRD-CH51-AI-GOVERNANCE-OPERATING-MODEL.
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, AsyncIterator

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app import tools as gov_tools
from app.agent import ReviewAssistant
from app.config import Settings, get_settings
from app.llm import build_drafter
from app.seed import seed
from app.store import Store, build_store
from app.tools import AccessDenied, GateError

_state: dict[str, Any] = {}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    _state.update(store=store, settings=settings, assistant=ReviewAssistant(store, build_drafter(settings)))
    mcp_server.bind_store(store)
    yield


app = FastAPI(
    title="AI Governance Operating Model Workspace (ch51)",
    version="0.1.0",
    description="Registers AI use cases, routes them through review gates in order, drafts review notes that cite "
                "the criteria, requires a named reviewer's decision at each gate, and produces a quarterly summary. "
                "PRD: PRD-CH51-AI-GOVERNANCE-OPERATING-MODEL.",
    lifespan=lifespan,
)


class ErrorOut(BaseModel):
    code: str
    message: str


class UseCaseIn(BaseModel):
    purpose: str = Field(min_length=20, max_length=500, examples=["Summarise synthetic claim notes for handlers"])
    data_types: list[str] = Field(min_length=1, max_length=10, examples=[["claim_text", "policy_number"]])
    data_source: str = Field(pattern=r"^(synthetic|anonymised|production)$")
    customer_affecting: bool = False
    human_in_loop: bool = False
    risk_rating: str = Field(default="medium", pattern=r"^(low|medium|high)$")


class UseCaseOut(BaseModel):
    id: str
    owner: str
    purpose: str
    data_types: list[str]
    data_source: str
    customer_affecting: bool
    human_in_loop: bool
    risk_rating: str
    status: str
    current_gate: int
    registered_on: str


class FindingOut(BaseModel):
    id: str
    text: str
    passed: bool


class AdvanceOut(BaseModel):
    use_case_id: str
    status: str
    gate_id: str | None
    note: str
    findings: list[FindingOut]
    trace: list[str]


class DecisionIn(BaseModel):
    gate_id: str = Field(pattern=r"^G[1-4]$")
    decision: str = Field(pattern=r"^(approve|reject)$")
    comment: str = Field(default="", max_length=300)


class DecisionOut(BaseModel):
    id: str
    use_case_id: str
    gate_id: str
    decision: str
    owner: str
    reviewer: str
    comment: str
    decided_on: str


class NoteOut(BaseModel):
    id: str
    use_case_id: str
    gate_id: str
    text: str
    criteria: list[str]
    all_passed: bool


class GateOut(BaseModel):
    id: str
    order: int
    name: str
    reviewer_role: str


class QuarterRow(BaseModel):
    use_case_id: str
    gate_id: str
    decision: str
    owner: str
    reviewer: str
    decided_on: str


class QuarterOut(BaseModel):
    quarter: str
    decisions: int
    approved: int
    rejected: int
    rows: list[QuarterRow]
    generated_ms: int


def _principal(x_principal: str | None, roles: set[str]) -> dict[str, Any]:
    try:
        return gov_tools.authorize(_state["store"], x_principal, roles)
    except AccessDenied as exc:
        status = 401 if exc.code == "unauthenticated" else 403
        raise HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})


def _use_case_or_404(use_case_id: str) -> dict[str, Any]:
    uc = _state["store"].get("use_case", use_case_id)
    if uc is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "use case not found"})
    return uc


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, str]:
    s: Settings = _state["settings"]
    return {"status": "ok", "model": s.model_provider, "store": "postgres" if s.database_url else "memory"}


@app.post("/v1/use-cases", response_model=UseCaseOut, status_code=201, tags=["use cases"],
          summary="Register an AI use case with owner, purpose and data types (use-case owner)",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def register(body: UseCaseIn, x_principal: str | None = Header(default=None)) -> UseCaseOut:
    _principal(x_principal, gov_tools.ROLES_SUBMIT)
    uc = gov_tools.register_use_case(_state["store"], x_principal or "", body.model_dump())
    return UseCaseOut(**uc)


@app.get("/v1/use-cases", response_model=list[UseCaseOut], tags=["use cases"],
         summary="Register of use cases: governance and board see all, an owner sees their own",
         responses={401: {"model": ErrorOut}})
def list_use_cases(x_principal: str | None = Header(default=None)) -> list[UseCaseOut]:
    p = _principal(x_principal, gov_tools.ROLES_READ_REGISTER | gov_tools.ROLES_SUBMIT)
    rows = _state["store"].list("use_case")
    if p["role"] == "use_case_owner":
        rows = [r for r in rows if r["owner"] == p["id"]]
    return [UseCaseOut(**r) for r in rows]


@app.get("/v1/use-cases/{use_case_id}", response_model=UseCaseOut, tags=["use cases"],
         summary="One use case with its current gate and status", responses={404: {"model": ErrorOut}})
def get_use_case(use_case_id: str, x_principal: str | None = Header(default=None)) -> UseCaseOut:
    p = _principal(x_principal, gov_tools.ROLES_READ_REGISTER | gov_tools.ROLES_SUBMIT)
    uc = _use_case_or_404(use_case_id)
    if p["role"] == "use_case_owner" and uc["owner"] != p["id"]:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "owners see their own use cases"})
    return UseCaseOut(**uc)


@app.post("/v1/use-cases/{use_case_id}/advance", response_model=AdvanceOut, tags=["review workflow"],
          summary="Run the review workflow to the next gate decision point (drafts the note, moves only on a decision)",
          responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def advance(use_case_id: str, x_principal: str | None = Header(default=None)) -> AdvanceOut:
    _principal(x_principal, gov_tools.ROLES_SUBMIT | gov_tools.ROLES_REVIEW)
    _use_case_or_404(use_case_id)
    r = _state["assistant"].advance(use_case_id)
    return AdvanceOut(use_case_id=r.use_case_id, status=r.status, gate_id=r.gate_id, note=r.note,
                      findings=[FindingOut(**f) for f in r.findings], trace=r.trace)


@app.post("/v1/use-cases/{use_case_id}/decisions", response_model=DecisionOut, status_code=201, tags=["review workflow"],
          summary="Record a named reviewer's approve or reject for a gate (role must match the gate)",
          responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def decide(use_case_id: str, body: DecisionIn, x_principal: str | None = Header(default=None)) -> DecisionOut:
    reviewer = _principal(x_principal, gov_tools.ROLES_REVIEW)
    try:
        rec = gov_tools.decide(_state["store"], use_case_id, body.gate_id, reviewer, body.decision, body.comment)
    except AccessDenied as exc:
        raise HTTPException(status_code=403, detail={"code": exc.code, "message": exc.message})
    except GateError as exc:
        status = 404 if exc.code == "not_found" else 409
        raise HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})
    return DecisionOut(**{k: rec[k] for k in DecisionOut.model_fields})


@app.get("/v1/use-cases/{use_case_id}/review-notes", response_model=list[NoteOut], tags=["review workflow"],
         summary="Review notes drafted for a use case, each citing its criteria", responses={403: {"model": ErrorOut}})
def notes(use_case_id: str, x_principal: str | None = Header(default=None)) -> list[NoteOut]:
    _principal(x_principal, gov_tools.ROLES_READ_REGISTER | gov_tools.ROLES_SUBMIT | gov_tools.ROLES_REVIEW)
    _use_case_or_404(use_case_id)
    return [NoteOut(**n) for n in _state["store"].list("review_note") if n["use_case_id"] == use_case_id]


@app.get("/v1/gates", response_model=list[GateOut], tags=["gates"], summary="The review gates in order",
         responses={401: {"model": ErrorOut}})
def gates_list(x_principal: str | None = Header(default=None)) -> list[GateOut]:
    _principal(x_principal, gov_tools.ROLES_READ_REGISTER | gov_tools.ROLES_SUBMIT | gov_tools.ROLES_REVIEW)
    return [GateOut(**g) for g in gov_tools.gates(_state["store"])]


@app.get("/v1/summaries/quarterly", response_model=QuarterOut, tags=["reports"],
         summary="Quarterly summary of gate decisions with owners and reviewers (governance and board)",
         responses={403: {"model": ErrorOut}})
def quarterly(quarter: str | None = Query(default=None, pattern=r"^\d{4}Q[1-4]$"),
              x_principal: str | None = Header(default=None)) -> QuarterOut:
    _principal(x_principal, gov_tools.ROLES_SUMMARY)
    started = time.monotonic()
    q = quarter or gov_tools.quarter_of(date.today().isoformat())
    summary = gov_tools.quarterly_summary(_state["store"], q)
    return QuarterOut(**summary, generated_ms=int((time.monotonic() - started) * 1000))
