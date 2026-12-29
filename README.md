# ch51: AI Governance Operating Model Workspace

A workspace for the governance office. A use case is registered with its owner, purpose and data types, then
moves through four review gates in order: intake and purpose, data privacy, risk and fairness, and board
approval. At each gate a review assistant checks the gate's criteria and drafts a note that cites the criteria
ids. The gate decision stays with a named reviewer whose role matches the gate, and the reviewer cannot be the
use-case owner. The workflow is a LangGraph graph, so it moves past a gate only on a recorded decision.

## Architecture and flow diagrams

Full versions with notes are in [`docs/`](docs/): [architecture](docs/architecture.md), [request flow](docs/request-flow.md), [agentic flow](docs/agentic-flow.md), and [MCP and tool invocations](docs/mcp-agent-invocations.md).

```mermaid
flowchart LR
  GW["Gateway"] --> API["FastAPI routes"]
  API --> AGENT["ReviewAssistant (LangGraph)"]
  API --> TOOLS["Register, criteria, decide"]
  AGENT --> TOOLS
  AGENT --> LLM["Drafter (offline or Bedrock)"]
  TOOLS --> STORE["Store (memory or PostgreSQL)"]
```

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "FastAPI"
  participant AG as "ReviewAssistant"
  C->>API: POST /v1/use-cases/{id}/advance
  API->>AG: advance(use_case_id)
  AG-->>API: status, note for the current gate
  API-->>C: 200 AdvanceOut
```

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> check_decision
  check_decision --> draft: approved, next gate
  check_decision --> awaiting_reviewer: no decision
  check_decision --> rejected: rejected
  check_decision --> approved: last gate approved
```

```mermaid
sequenceDiagram
  participant H as "MCP host"
  participant MS as "MCP server"
  H->>MS: gate.decide(principal_id, use_case_id, gate_id, decision)
  MS-->>H: recorded, or denied (role must match the gate)
```

## Architecture

- `app/tools.py`: the register, the criteria (`CRITERIA`, pure checks per gate), `decide` (role match,
  separation of duties, criteria must pass before approval), the quarterly summary, and role checks.
- `app/agent.py`: `ReviewAssistant`, a LangGraph `StateGraph`:
  `START -> draft (criteria + note) -> check_decision (read the reviewer's decision)`, then `draft` for the
  next gate on approval, or `END` (awaiting reviewer, rejected, or approved). The graph never writes a decision.
- `app/llm.py`: draft adapter. `OfflineDrafter` is deterministic. `BedrockDrafter` uses Converse when
  `GOV_MODEL_PROVIDER=bedrock`.
- `app/mcp_server.py`: MCP tools for registration, workflow status and a reviewer decision.
- `app/main.py`: FastAPI app.
- Roles: `use_case_owner` (register, advance, own cases), `governance_lead` (gates G1 and G4 decisions, register,
  summary), `privacy_reviewer` (G2), `risk_reviewer` (G3), `board_secretary` (read register and summary).
- Store: records in PostgreSQL (`pgvector/pgvector:pg16`) via JSONB, or in memory for tests.

```
register -> G1 draft -> [reviewer decision] -> G2 draft -> [decision] -> G3 draft -> [decision] -> G4 -> approved
```

## Endpoints

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health/live` | none | Liveness |
| GET | `/health/ready` | none | Readiness |
| POST | `/v1/use-cases` | use_case_owner | Register a use case (purpose at least 20 characters) |
| GET | `/v1/use-cases` | governance_lead, board_secretary, owner (own only) | The register |
| GET | `/v1/use-cases/{id}` | same, owner of the case | One use case |
| POST | `/v1/use-cases/{id}/advance` | owner, reviewers | Run the workflow to its next decision point |
| POST | `/v1/use-cases/{id}/decisions` | reviewer for the gate | Approve or reject a gate (409 when criteria fail or the reviewer owns the case) |
| GET | `/v1/use-cases/{id}/review-notes` | governance, board, owner, reviewers | Drafted notes with cited criteria |
| GET | `/v1/gates` | any known role | The four gates in order |
| GET | `/v1/summaries/quarterly?quarter=2026Q4` | governance_lead, board_secretary | Decisions with owners and reviewers |

Swagger UI: `/docs`. OpenAPI: `/openapi.json`. Errors use `{"code", "message"}`.

## MCP tools

- `usecase.register(principal_id, purpose, data_types, data_source, ...)`: use-case owner.
- `usecase.status(principal_id, use_case_id)`: runs the workflow to the next decision point.
- `gate.decide(principal_id, use_case_id, gate_id, decision, comment)`: the gate's reviewer role.

## Run with Docker Compose

```
docker compose up --build
curl http://localhost:19051/health/live
open http://localhost:19051/docs
```

Ports: API `19051`, Postgres `25051`. The demo database password is local-only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured: **29 passed**, line coverage **89%** of `app/`.

Acceptance criteria covered offline (names in `tests/unit/test_acceptance.py`):
- `test_use_case_cannot_pass_a_gate_without_a_reviewer_decision`: three advances without a decision leave the case at G1.
- `test_each_review_note_cites_the_criteria`
- `test_owners_and_reviewers_are_recorded_for_every_decision`
- `test_quarterly_summary_generates_in_under_a_minute`

Other tests: the graph paths (waits, moves on approval, ends on rejection, completes after four approvals),
separation of duties (`test_owner_cannot_decide_their_own_use_case`), wrong-role refusal, approval refused when
criteria fail (409), and the MCP tool list.

## Not exercised

- AWS Step Functions (the gates run in LangGraph in-process, not as a Step Functions state machine), Amazon
  DynamoDB (register), Amazon S3 (documents), AWS IAM Identity Center (reviewer roles are roster records here),
  and Amazon Bedrock (`BedrockDrafter`, only with `GOV_MODEL_PROVIDER=bedrock`) are not called.
- Criteria that need live AWS or a real review: reviewer roles from IAM Identity Center, documents in S3, and the
  quarterly summary on real records. Legal sign-off and regulatory filing are out of scope. Production readiness
  is not claimed.

## Docker check (recorded)

Run on this machine with `docker compose up -d --build`, then `docker compose down` (exit 0):

- `GET /health/live` returned `{"status":"ok"}` (HTTP 200).
- `POST /v1/use-cases` as `owner-01` (synthetic purpose, `data_source` synthetic) returned HTTP 201, status `submitted`.
- `GET /v1/use-cases` as `gov-01` returned HTTP 200 with the new use case.
- `GET /v1/gates` as `gov-01` returned HTTP 200 with gates G1 to G4 in order.
- `POST /v1/use-cases/{id}/advance` as `owner-01` returned HTTP 200: status `awaiting_reviewer` at gate G1, with two
  passed checklist findings.
- `GET /v1/summaries/quarterly` as `gov-01` returned HTTP 200 (no decisions yet in this stack).
