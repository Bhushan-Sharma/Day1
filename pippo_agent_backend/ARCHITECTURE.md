# Pippo Architecture

## Runtime flow

```text
User
  -> React chat
  -> FastAPI chat route
  -> LangGraph orchestrator
  -> understand node
  -> conditional route
  -> tool execution or direct response
  -> result observation and response
  -> SQLAlchemy persistence
```

## Agent graph

Pippo uses one central `PippoOrchestrator` graph with typed state and conditional routing. Provider decisions are created through a shared LLM factory, while tool names are resolved only against a server-owned tool registry.

## Persistence

SQLAlchemy models cover users, conversations, messages, tasks, steps, tool executions, integrations, approvals, preferences, and audit-ready records. Sensitive actions will use exact user/action-bound approval records.

## Security boundaries

- API keys remain server-side.
- Frontend requests use a centralized Axios client.
- Tool calls are allowlisted in the backend.
- Approval operations verify both request ownership and pending status.
- Mock providers must never report real external side effects.
