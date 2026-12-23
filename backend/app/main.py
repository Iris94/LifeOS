import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class _SuppressModelsProbe(logging.Filter):
    """Drop uvicorn access lines for GET /v1/models.

    Local tools (OpenChamber/OpenCode) probe localhost ports every ~30 s
    asking /health and /v1/models to discover LLM servers. LifeOS is not an
    LLM provider, so the probe always 404s and only fills the dev terminal.
    The response stays 404; only the access-log line is filtered.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args or ()
        # uvicorn access args: (client, method, full_path, version, status)
        return not (len(args) >= 3 and args[1] == "GET" and args[2] == "/v1/models")


async def _scheduler_loop(interval_seconds: int) -> None:
    from app.core.database import async_session_factory
    from app.services.jobs import run_due_jobs

    while True:
        try:
            async with async_session_factory() as session:
                await run_due_jobs(session)
                try:
                    from app.services.car.trips import finalize_all_vehicle_trips

                    await finalize_all_vehicle_trips(session)
                except Exception:
                    logger.exception("Car trip finalization failed")
        except Exception:
            logger.exception("Scheduler tick failed")
        await asyncio.sleep(interval_seconds)


async def _nightly_loop(interval_seconds: int) -> None:
    """Night work on projects takes long, so it runs beside the scheduler
    and never holds up the other jobs."""
    from app.core.database import async_session_factory
    from app.services.jobs import run_nightly_if_due

    while True:
        try:
            async with async_session_factory() as session:
                await run_nightly_if_due(session)
        except Exception:
            logger.exception("Night work failed")
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    tasks: list[asyncio.Task] = []
    if settings.scheduler_enabled:
        interval = settings.scheduler_interval_seconds
        tasks = [
            asyncio.create_task(_scheduler_loop(interval)),
            asyncio.create_task(_nightly_loop(interval)),
        ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Life OS API", lifespan=lifespan)
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _SuppressModelsProbe) for f in access_logger.filters):
        access_logger.addFilter(_SuppressModelsProbe())
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
