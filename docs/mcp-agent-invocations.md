# MCP and tool invocations: ch51

This sequence shows how an MCP host calls the tools in `app/mcp_server.py`. Each tool identifies the caller by `principal_id` and runs `authorize` with its allowed roles first. `gate.decide` records a named reviewer's decision, and the reviewer's role must match the gate. The model never decides a gate.

```mermaid
sequenceDiagram
  participant H as "MCP host"
  participant MS as "app/mcp_server.py"
  participant T as "app/tools.py"
  participant AG as "app/agent.py ReviewAssistant"
  participant S as "app/store.py Store"
  H->>MS: usecase.status(principal_id, use_case_id)
  MS->>T: authorize (use_case_owner or reviewer)
  MS->>AG: advance(use_case_id)
  AG->>S: put review_note, update use_case status
  MS-->>H: status, gate_id, note
  H->>MS: gate.decide(principal_id, use_case_id, gate_id, decision)
  MS->>T: authorize (reviewer roles)
  alt reviewer role does not match gate, or reviewer owns the case
    MS-->>H: AccessDenied or GateError
  else criteria not met on approve
    MS-->>H: GateError criteria_not_met
  else recorded
    MS->>T: decide(...)
    T->>S: put gate_decision
    MS-->>H: decision record
  end
```
