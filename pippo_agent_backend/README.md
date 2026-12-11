# Pippo Agent Backend

FastAPI and LangGraph backend for the Pippo personal AI assistant.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

PostgreSQL is the production database configuration. SQLite is the development default.

Configure `LLM_PROVIDER=openai` or `LLM_PROVIDER=gemini` and provide the matching API key to enable live LLM structured decisions. Without a key, Pippo uses a clearly isolated local development provider and still supports calculator and UTC-time demonstrations.

## API

- `GET /health`
- `POST /api/chat`
- `GET /api/tasks`
- `GET /api/approvals`
- `POST /api/approvals/{approval_id}`
- `GET /api/integrations`
- `GET|PUT /api/users/preferences`

The demo user is selected by the `X-User-ID` header.
