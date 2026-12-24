"""Standalone scheduler process (no HTTP server).

Runs the same due-jobs loop the API lifespan can start, so production can
run exactly one scheduler instance next to the API (see
docker-compose.prod.yml). Usage: ``python -m app.scheduler``.

Both loops run here: due jobs AND the projects night work. The API
container forces its own scheduler off, so this process is the only
place the night loop ever runs in production.
"""

import asyncio

from app.core.config import get_settings
from app.main import _nightly_loop, _scheduler_loop


async def _run(interval_seconds: int) -> None:
    await asyncio.gather(
        _scheduler_loop(interval_seconds),
        _nightly_loop(interval_seconds),
    )


async def main() -> None:
    await _run(get_settings().scheduler_interval_seconds)


if __name__ == "__main__":
    asyncio.run(main())
