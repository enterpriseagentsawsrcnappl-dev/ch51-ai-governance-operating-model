# Agentic flow: ch51 ReviewAssistant

This state diagram shows the review assistant's LangGraph graph in `app/agent.py`. The graph has two nodes, `draft` and `check_decision`. A gate advances only when a named reviewer has recorded an approval, and the graph ends when it is waiting for a reviewer, rejected or approved. The graph never writes a decision; the draft note is for the reviewer.

```mermaid
stateDiagram-v2
  [*] --> draft
  draft: draft (evaluate_gate, write review_note)
  draft --> check_decision
  check_decision: check_decision (read recorded decision)
  check_decision --> draft: advanced (approved, next gate)
  check_decision --> awaiting_reviewer: no decision yet
  check_decision --> rejected: reviewer rejected
  check_decision --> approved: approved at last gate
  awaiting_reviewer --> [*]
  rejected --> [*]
  approved --> [*]
```
