from fastapi import APIRouter, Depends

from app.api import agents, body, car, chat, council, dashboard, domains, finances, forge, goals, hunt, imports, integrations, jobs, projects, providers, schedule, voice, webhooks
from app.core.auth import get_current_user

api_router = APIRouter(prefix="/api")
# Single-owner gate on everything except the SMS webhook, which MacroDroid
# calls with its own X-API-Key and cannot carry a user JWT.
_auth = [Depends(get_current_user)]
api_router.include_router(providers.router, dependencies=_auth)
api_router.include_router(domains.router, dependencies=_auth)
api_router.include_router(agents.router, dependencies=_auth)
api_router.include_router(body.router, dependencies=_auth)
api_router.include_router(chat.router, dependencies=_auth)
api_router.include_router(jobs.router, dependencies=_auth)
api_router.include_router(forge.router, dependencies=_auth)
api_router.include_router(dashboard.router, dependencies=_auth)
api_router.include_router(finances.router, dependencies=_auth)
api_router.include_router(car.router, dependencies=_auth)
api_router.include_router(goals.router, dependencies=_auth)
api_router.include_router(schedule.router, dependencies=_auth)
api_router.include_router(projects.router, dependencies=_auth)
api_router.include_router(hunt.router, dependencies=_auth)
api_router.include_router(imports.router, dependencies=_auth)
api_router.include_router(voice.router, dependencies=_auth)
api_router.include_router(integrations.router, dependencies=_auth)
api_router.include_router(council.router, dependencies=_auth)
api_router.include_router(webhooks.router)
