# Request flow: ch51 advance a use case

This sequence follows one call to `POST /v1/use-cases/{id}/advance` through the role check, the LangGraph review workflow, the criteria checks and the store. The workflow drafts a note for the current gate and reads the recorded decision. It moves to the next gate only when a reviewer has approved, and it never writes a decision itself.

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "app/main.py"
  participant AG as "app/agent.py ReviewAssistant"
  participant T as "app/tools.py"
  participant D as "app/llm.py Drafter"
  participant S as "app/store.py Store"
  C->>API: POST /v1/use-cases/{id}/advance (X-Principal)
  API->>T: authorize (use_case_owner or reviewer)
  alt missing or unknown principal, or wrong role
    API-->>C: 401 or 403 {code, message}
  else allowed
    API->>AG: advance(use_case_id)
    AG->>S: get use_case
    AG->>T: evaluate_gate(use_case, gate_id)
    AG->>D: draft(gate_name, criteria lines)
    AG->>S: put review_note (cites criteria ids)
    AG->>T: decision_for(use_case, gate_id)
    alt no decision yet
      AG->>S: put use_case status awaiting_reviewer
    else reject
      AG->>S: put use_case status rejected
    else approve
      AG->>S: put use_case status advanced or approved
    end
    AG-->>API: AdvanceResult (status, gate_id, note, findings)
    API-->>C: 200 AdvanceOut
  end
```
