from fastapi import APIRouter

from app.api.v1 import actions, conversations, health, session, stateless, tools

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(session.router)
api_router.include_router(conversations.router)
api_router.include_router(tools.router)
api_router.include_router(actions.router)
api_router.include_router(stateless.router)
