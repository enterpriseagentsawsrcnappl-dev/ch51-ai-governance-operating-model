# Architecture: ch51 AI Governance Operating Model Workspace

This diagram shows the governance workspace's components and how they relate. The FastAPI routes and the MCP server both use the review assistant, a LangGraph workflow that drafts a review note per gate and reads the reviewer's recorded decision. Rules, gates and decisions live in `app/tools.py`, and every record is kept in the store. The drafter defaults to an offline stand-in and calls Amazon Bedrock only when `GOV_MODEL_PROVIDER=bedrock`.

```mermaid
flowchart LR
  GW["Gateway (X-Principal header)"] --> API["app/main.py FastAPI routes"]
  MCPH["MCP host"] --> MCP["app/mcp_server.py FastMCP tools"]
  API --> TOOLS["app/tools.py register, criteria, decide, summary"]
  MCP --> TOOLS
  API --> AGENT["app/agent.py ReviewAssistant (LangGraph)"]
  MCP --> AGENT
  AGENT --> TOOLS
  AGENT --> LLM["app/llm.py Drafter"]
  LLM --> OFF["OfflineDrafter (default stand-in)"]
  LLM --> BED["BedrockDrafter (Amazon Bedrock, optional)"]
  TOOLS --> STORE["app/store.py Store"]
  AGENT --> STORE
  STORE --> MEM["MemoryStore (tests and demo)"]
  STORE --> PG["PostgreSQL JSONB (pgvector image in compose)"]
```
