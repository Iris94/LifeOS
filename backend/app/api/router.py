from fastapi import APIRouter

from app.api import agents, body, chat, domains, providers

api_router = APIRouter(prefix="/api")
api_router.include_router(providers.router)
api_router.include_router(domains.router)
api_router.include_router(agents.router)
api_router.include_router(body.router)
api_router.include_router(chat.router)
