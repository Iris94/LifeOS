"""Standalone scheduler process (no HTTP server).

Runs the same due-jobs loop the API lifespan can start, so production can
run exactly one scheduler instance next to the API (see
docker-compose.prod.yml). Usage: ``python -m app.scheduler``.
"""

import asyncio

from app.core.config import get_settings
from app.main import _scheduler_loop


async def main() -> None:
    await _scheduler_loop(get_settings().scheduler_interval_seconds)


if __name__ == "__main__":
    asyncio.run(main())
