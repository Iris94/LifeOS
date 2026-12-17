"""Reversible body-proposal test scenario (development only).

Seeds 30 days of obviously-declining training + junk-food entries with
deterministic IDs, triggers the body proposal review, and can clean up
exactly what it created (seeded rows, the job run, its report/proposals
and agent runs, plus restoring the body document snapshot taken at seed
time). Nothing here runs automatically: every mutating mode needs
``--apply``.

    python -m app.body_test_scenario seed --apply
    python -m app.body_test_scenario trigger --apply
    python -m app.body_test_scenario cleanup --apply
"""

import argparse
import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.models.domain_document import DomainDocument, DomainDocumentRevision
from app.models.food_entry import FoodEntry
from app.models.job_run import JobRun
from app.models.workout_log import WorkoutLog
from app.models.workout_template import WorkoutTemplate
from app.services import documents
from app.services.jobs import run_job

STATE_PATH = Path(__file__).resolve().parent.parent / ".body_test_scenario_state.json"
MARKER = "TESTSCENARIO"


def _uid(kind: str, key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"lifeos-body-test-scenario:{kind}:{key}")


def _scenario_dates(today: date) -> dict:
    return {
        "as_of": today,
        "previous_offsets": [26, 23, 20, 17, 14],
        "current_offsets": [13, 10, 7, 4],
        "skipped_offsets": [3, 1],
        "good_food_offsets": [20, 16, 9],
        "junk_food_offsets": [5, 2, 0],
    }


async def _seed(session, *, apply: bool) -> dict:
    today = date.today()
    dates = _scenario_dates(today)
    template_id = _uid("template", "upper-body")

    log_specs = []
    for offset in dates["previous_offsets"]:
        log_specs.append((offset, 15, 2700, "Felt strong today."))
    for offset in dates["current_offsets"]:
        log_specs.append((offset, 10, 1800, "A bit tired."))
    for offset in dates["skipped_offsets"]:
        log_specs.append((offset, 0, 600, "Cut it short, no energy."))

    food_specs = []
    for offset in dates["good_food_offsets"]:
        food_specs.append(
            (
                offset,
                "Chicken, rice and vegetables for lunch; eggs and salmon for dinner.",
                "done",
                {
                    "summary": "High-protein whole-food day.",
                    "estimate": {
                        "kcal_min": 2100,
                        "kcal_max": 2400,
                        "protein_g": 150,
                        "carbs_g": 180,
                        "fat_g": 70,
                    },
                    "observations": ["Protein target covered."],
                    "priority": 3,
                },
            )
        )
    for offset in dates["junk_food_offsets"]:
        food_specs.append(
            (
                offset,
                "Burger and fries with soda; chips and candy in the evening.",
                "none",
                None,
            )
        )

    existing_ids = []
    if apply:
        existing = await session.get(WorkoutTemplate, template_id)
        if existing is None:
            session.add(
                WorkoutTemplate(
                    id=template_id,
                    name=f"{MARKER} Upper body",
                    environment="home",
                    color_key="red",
                    icon_key="dumbbell",
                    is_timed=False,
                    duration_sec=None,
                    exercises=[
                        {
                            "exercise_id": "Pushups",
                            "name": "Pushups",
                            "mode": "reps",
                            "sets": 3,
                            "reps": 10,
                            "duration_sec": None,
                            "weight_kg": None,
                        },
                        {
                            "exercise_id": "Incline_Inner_Biceps_Curl",
                            "name": "Incline Inner Biceps Curl",
                            "mode": "reps",
                            "sets": 2,
                            "reps": 12,
                            "duration_sec": None,
                            "weight_kg": None,
                        },
                    ],
                    created_by="user",
                )
            )
        for offset, top_reps, duration, notes in log_specs:
            log_id = _uid("log", str(offset))
            if await session.get(WorkoutLog, log_id) is None:
                session.add(
                    WorkoutLog(
                        id=log_id,
                        template_id=template_id,
                        workout_name=f"{MARKER} Upper body",
                        environment="home",
                        color_key="red",
                        icon_key="dumbbell",
                        is_timed=False,
                        performed_on=today - timedelta(days=offset),
                        duration_sec=duration,
                        exercises=[
                            {
                                "exercise_id": "Pushups",
                                "name": "Pushups",
                                "mode": "reps",
                                "sets": [
                                    {"reps": top_reps, "duration_sec": None, "weight_kg": None},
                                    {"reps": max(top_reps - 3, 0), "duration_sec": None, "weight_kg": None},
                                ],
                            },
                            {
                                "exercise_id": "Incline_Inner_Biceps_Curl",
                                "name": "Incline Inner Biceps Curl",
                                "mode": "reps",
                                "sets": [
                                    {
                                        "reps": max(top_reps - 2, 0),
                                        "duration_sec": None,
                                        "weight_kg": None,
                                    }
                                ],
                            },
                        ],
                        notes=notes,
                        created_by="user",
                    )
                )
            existing_ids.append(str(log_id))
        for offset, text, status, analysis in food_specs:
            food_id = _uid("food", str(offset))
            if await session.get(FoodEntry, food_id) is None:
                day = today - timedelta(days=offset)
                session.add(
                    FoodEntry(
                        id=food_id,
                        eaten_from=day,
                        eaten_to=day,
                        raw_text=text,
                        analysis_status=status,
                        analysis=analysis,
                        created_by="user",
                    )
                )
            existing_ids.append(str(food_id))
        await session.commit()

    body_doc = await documents.get_document(session, "body")
    neuro_doc = await documents.get_document(session, "neuro")
    revision_ids = []
    if body_doc is not None:
        revision_ids = [
            str(r.id) for r in await documents.list_revisions(session, body_doc.id)
        ]

    def doc_snapshot(doc):
        if doc is None:
            return None
        return {
            "id": str(doc.id),
            "content_md": doc.content_md,
            "version": doc.version,
            "watermark_run_id": str(doc.watermark_run_id) if doc.watermark_run_id else None,
            "watermark_at": doc.watermark_at.isoformat() if doc.watermark_at else None,
            "generated_by_agent_id": (
                str(doc.generated_by_agent_id) if doc.generated_by_agent_id else None
            ),
        }

    state = {
        "marker": MARKER,
        "apply": apply,
        "seeded_at": datetime.now(timezone.utc).isoformat(),
        "as_of": str(today),
        "template_id": str(template_id),
        "log_ids": [str(_uid("log", str(spec[0]))) for spec in log_specs],
        "food_ids": [str(_uid("food", str(spec[0]))) for spec in food_specs],
        "body_document_before": doc_snapshot(body_doc),
        "neuro_document_before": doc_snapshot(neuro_doc),
        "body_revision_ids_before": revision_ids,
        "job_run_ids": [],
        "agent_run_ids": [],
        "report_ids": [],
        "proposal_ids": [],
        "briefing_ids": [],
    }
    if apply:
        STATE_PATH.write_text(json.dumps(state, indent=2))
    return state


async def _trigger(session, state: dict, *, apply: bool) -> dict:
    as_of = date.fromisoformat(state["as_of"])
    if not apply:
        return {"would_run": "body/proposal_review", "as_of": str(as_of)}
    run = await run_job(
        session,
        domain="body",
        cadence="proposal_review",
        trigger="cli",
        as_of=as_of,
        force=True,
    )
    output = run.output or {}
    state["job_run_ids"].append(str(run.id))
    if output.get("agent_run_id"):
        state["agent_run_ids"].append(output["agent_run_id"])
    if output.get("report_id"):
        state["report_ids"].append(output["report_id"])
    state["proposal_ids"].extend(output.get("proposal_ids") or [])
    STATE_PATH.write_text(json.dumps(state, indent=2))
    return {
        "job_run_id": str(run.id),
        "status": run.status,
        "output": output,
    }


async def _cleanup(session, state: dict, *, apply: bool) -> dict:
    if not apply:
        return {"would_delete": "seeded rows and scenario artifacts", "state": state.get("as_of")}

    deleted = {"proposals": 0, "reports": 0, "job_runs": 0, "agent_runs": 0,
               "logs": 0, "foods": 0, "templates": 0, "revisions": 0}

    proposal_ids = [UUID(pid) for pid in state.get("proposal_ids", [])]
    extra_template_ids: list[UUID] = []
    proposals = list((await session.execute(select(AgentProposal))).scalars().all())
    for proposal in proposals:
        if proposal.id in proposal_ids:
            if proposal.applied_resource_id and proposal.kind == "workout_create":
                try:
                    extra_template_ids.append(UUID(proposal.applied_resource_id))
                except ValueError:
                    pass
            await session.delete(proposal)
            deleted["proposals"] += 1
    await session.commit()

    for report_id in state.get("report_ids", []):
        report = await session.get(AgentReport, UUID(report_id))
        if report is not None:
            await session.delete(report)
            deleted["reports"] += 1
    await session.commit()

    for run_id in state.get("job_run_ids", []):
        job_run = await session.get(JobRun, UUID(run_id))
        if job_run is not None:
            await session.delete(job_run)
            deleted["job_runs"] += 1
    await session.commit()

    # Restore (or remove) the body/neuro documents to their pre-seed state.
    for key in ("body_document_before", "neuro_document_before"):
        snapshot = state.get(key)
        domain = "body" if key.startswith("body") else "neuro"
        doc = await documents.get_document(session, domain)
        if doc is None:
            continue
        if snapshot is None:
            revisions = await documents.list_revisions(session, doc.id)
            for revision in revisions:
                await session.delete(revision)
                deleted["revisions"] += 1
            await session.delete(doc)
        else:
            keep = set(state.get("body_revision_ids_before", [])) if domain == "body" else None
            revisions = await documents.list_revisions(session, doc.id)
            for revision in revisions:
                if keep is None or str(revision.id) not in keep:
                    await session.delete(revision)
                    deleted["revisions"] += 1
            doc.content_md = snapshot["content_md"]
            doc.version = snapshot["version"]
            doc.watermark_run_id = (
                UUID(snapshot["watermark_run_id"]) if snapshot.get("watermark_run_id") else None
            )
            doc.watermark_at = (
                datetime.fromisoformat(snapshot["watermark_at"])
                if snapshot.get("watermark_at")
                else None
            )
            doc.generated_by_agent_id = (
                UUID(snapshot["generated_by_agent_id"])
                if snapshot.get("generated_by_agent_id")
                else None
            )
            doc.updated_at = datetime.now(timezone.utc)
        await session.commit()

    for log_id in state.get("log_ids", []):
        log = await session.get(WorkoutLog, UUID(log_id))
        if log is not None:
            await session.delete(log)
            deleted["logs"] += 1
    await session.commit()
    for food_id in state.get("food_ids", []):
        food = await session.get(FoodEntry, UUID(food_id))
        if food is not None:
            await session.delete(food)
            deleted["foods"] += 1
    await session.commit()

    template_ids = [UUID(state["template_id"])] + extra_template_ids
    for template_id in template_ids:
        template = await session.get(WorkoutTemplate, template_id)
        if template is not None and template.name.startswith(MARKER):
            await session.delete(template)
            deleted["templates"] += 1
    await session.commit()

    for run_id in set(state.get("agent_run_ids", [])):
        agent_run = await session.get(AgentRun, UUID(run_id))
        if agent_run is not None:
            await session.delete(agent_run)
            deleted["agent_runs"] += 1
    await session.commit()
    return {"deleted": deleted}


async def _main_async(args) -> int:
    if args.command == "cleanup":
        if not STATE_PATH.exists():
            print(json.dumps({"error": f"no state file at {STATE_PATH}; run seed first"}))
            return 2
        state = json.loads(STATE_PATH.read_text())
        async with async_session_factory() as session:
            result = await _cleanup(session, state, apply=args.apply)
        print(json.dumps(result, indent=2))
        if args.apply:
            STATE_PATH.unlink(missing_ok=True)
        return 0

    async with async_session_factory() as session:
        if args.command == "seed":
            state = await _seed(session, apply=args.apply)
            print(json.dumps({k: state[k] for k in ("apply", "as_of", "template_id", "log_ids", "food_ids")}, indent=2))
            return 0
        if args.command == "trigger":
            if not STATE_PATH.exists():
                print(json.dumps({"error": "run seed --apply first"}))
                return 2
            state = json.loads(STATE_PATH.read_text())
            result = await _trigger(session, state, apply=args.apply)
            print(json.dumps(result, indent=2, default=str))
            return 0
    return 2


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.body_test_scenario", description="Reversible body proposal test scenario")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("seed", "trigger", "cleanup"):
        child = sub.add_parser(name)
        child.add_argument("--apply", action="store_true", help="actually mutate the database")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main_async(args)))


if __name__ == "__main__":
    main()
