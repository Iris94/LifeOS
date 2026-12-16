from fastapi import APIRouter

from app.api import agents, chat, providers

api_router = APIRouter(prefix="/api")
api_router.include_router(providers.router)
api_router.include_router(agents.router)
api_router.include_router(chat.router)
