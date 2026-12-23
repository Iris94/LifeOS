"""Manual job trigger: the same code path the scheduler uses, runnable
without a running server (the database and providers are all it needs).

    python -m app.jobs_cli list
    python -m app.jobs_cli due [--as-of YYYY-MM-DD]
    python -m app.jobs_cli run --domain body --cadence weekly [--force]
        [--as-of YYYY-MM-DD] [--period-start YYYY-MM-DD --period-end YYYY-MM-DD]
"""

import argparse
import asyncio
import json
from datetime import date

from app.core.database import async_session_factory
from app.models.schemas import JobRunOut
from app.services.jobs import JOB_DEFINITIONS, JobNotFoundError, run_due_jobs, run_job


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


async def _main_async(args: argparse.Namespace) -> int:
    if args.command == "list":
        print(json.dumps([d.as_dict() for d in JOB_DEFINITIONS], indent=2))
        return 0

    as_of = _parse_date(args.as_of)
    async with async_session_factory() as session:
        try:
            if args.command == "due":
                runs = await run_due_jobs(session, as_of=as_of, trigger="cli")
                print(
                    json.dumps(
                        [JobRunOut.model_validate(r).model_dump(mode="json") for r in runs],
                        indent=2,
                    )
                )
                return 0
            run = await run_job(
                session,
                domain=args.domain,
                cadence=args.cadence,
                trigger="cli",
                as_of=as_of,
                period_start=_parse_date(args.period_start),
                period_end=_parse_date(args.period_end),
                force=args.force,
            )
        except JobNotFoundError as exc:
            print(json.dumps({"error": str(exc)}))
            return 2
        except Exception as exc:
            print(json.dumps({"error": str(exc)[:2000]}))
            return 1
    print(json.dumps(JobRunOut.model_validate(run).model_dump(mode="json"), indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.jobs_cli", description="LifeOS domain jobs")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List registered jobs")
    due = sub.add_parser("due", help="Run every job that is due")
    due.add_argument("--as-of", default=None, help="YYYY-MM-DD (default: today)")
    run = sub.add_parser("run", help="Run one job now")
    run.add_argument("--domain", required=True)
    run.add_argument("--cadence", required=True, help="daily | weekly | monthly | proposal_review | opinion_review | memory | nightly")
    run.add_argument("--as-of", default=None, help="YYYY-MM-DD (default: today)")
    run.add_argument("--period-start", default=None)
    run.add_argument("--period-end", default=None)
    run.add_argument("--force", action="store_true", help="rerun even if this period already ran")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main_async(args)))


if __name__ == "__main__":
    main()
