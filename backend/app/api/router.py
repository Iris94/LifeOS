from fastapi import APIRouter

from app.api import agents, body, car, chat, dashboard, domains, finances, forge, goals, jobs, providers, schedule, webhooks

api_router = APIRouter(prefix="/api")
api_router.include_router(providers.router)
api_router.include_router(domains.router)
api_router.include_router(agents.router)
api_router.include_router(body.router)
api_router.include_router(chat.router)
api_router.include_router(jobs.router)
api_router.include_router(forge.router)
api_router.include_router(dashboard.router)
api_router.include_router(finances.router)
api_router.include_router(car.router)
api_router.include_router(goals.router)
api_router.include_router(schedule.router)
api_router.include_router(webhooks.router)
