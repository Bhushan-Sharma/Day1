"""HTTP API + web chat UI.

    uvicorn booking_agent.app.server:app --reload

POST /api/sessions        {"environment_type": "clinic" | "flourish" | "auto", "client_ui": "text" | "rich"}
POST /api/chat            {"session_id": "...", "message": "..."}
GET  /api/sessions/{id}   session state (environment, pending booking, completed bookings)
GET  /m                   mobile chat app (add ?env=clinic|flourish|auto to fix the environment)
GET  /                    desktop chat UI with tool-call inspector
/mock/clinic, /mock/flourish   the in-process MOCK backends (when no real URLs are configured)

The host application supplies environment_type when it creates the session; it can
also be passed as the X-Environment-Type header.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..core.runtime import ENVIRONMENT_TYPES
from ..factory import AppContainer, build_container

STATIC = Path(__file__).parent / "static"


class CreateSession(BaseModel):
    environment_type: Optional[str] = None
    client_ui: Literal["text", "rich"] = "text"


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    environment_type: Optional[str] = None
    client_ui: Literal["text", "rich"] = "text"


def create_app(container: Optional[AppContainer] = None) -> FastAPI:
    holder = {"c": container}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if holder["c"] is None:
            holder["c"] = build_container()
        for name, mock in holder["c"].mock_apps.items():
            app.mount(f"/mock/{name}", mock)
        yield
        await holder["c"].aclose()

    app = FastAPI(title="Interactive AI Booking Agent", version="0.1.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def c() -> AppContainer:
        return holder["c"]

    def resolve_env(*candidates: Optional[str]) -> str:
        env = next((x for x in candidates if x), None) or c().settings.environment_type
        if env not in ENVIRONMENT_TYPES:
            raise HTTPException(422, f"environment_type must be one of {list(ENVIRONMENT_TYPES)}")
        return env

    @app.get("/health")
    async def health():
        s = c().settings
        return {
            "status": "ok",
            "llm_provider": s.llm_provider,
            "clinic_backend": s.clinic_api_url or "in-process mock",
            "flourish_backend": s.flourish_api_url or "in-process mock",
        }

    @app.post("/api/sessions")
    async def create_session(body: CreateSession, x_environment_type: Optional[str] = Header(None)):
        session = c().sessions.create(resolve_env(body.environment_type, x_environment_type), body.client_ui)
        return session.snapshot()

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: str):
        session = c().sessions.get(session_id)
        if not session:
            raise HTTPException(404, "Unknown session")
        return session.snapshot()

    @app.post("/api/chat")
    async def chat(body: ChatRequest, x_environment_type: Optional[str] = Header(None)):
        session = c().sessions.get(body.session_id) if body.session_id else None
        if session is None:
            session = c().sessions.create(resolve_env(body.environment_type, x_environment_type), body.client_ui)
        reply = await c().agent.handle_message(session, body.message)
        return {"session_id": session.id, "reply": reply.text, "tool_calls": reply.tool_calls, "state": reply.state}

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/m")
    async def mobile():
        return FileResponse(STATIC / "mobile.html")

    @app.get("/manifest.webmanifest")
    async def manifest():
        return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")

    return app


app = create_app()
