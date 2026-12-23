"""Minimal in-memory async session fake for API tests (no real database)."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.sql.operators import is_, is_not

from app.models.agent import Agent
from app.models.agent_inbox import AgentInbox
from app.models.council_session import CouncilSession
from app.models.agent_proposal import AgentProposal
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.models.ai_provider import AiProvider
from app.models.car_entry import CarEntry
from app.models.car_vehicle import CarVehicle
from app.models.car_trip import CarLocationPing, CarTrip
from app.models.chat_message import ChatMessage
from app.models.chat_pending_action import ChatPendingAction
from app.models.domain_document import DomainDocument, DomainDocumentRevision
from app.models.finance_category import FinanceCategory
from app.models.finance_monthly_item import FinanceMonthlyItem
from app.models.finance_transaction import FinanceTransaction
from app.models.food_entry import FoodEntry
from app.models.goal import Goal
from app.models.hunt import Hunt, HuntEntry
from app.models.integration import Integration
from app.models.job_run import JobRun
from app.models.memory_note import MemoryNote
from app.models.project import Project, ProjectDocument
from app.models.schedule_event import ScheduleEvent
from app.models.schedule_note import ScheduleNote
from app.models.neuro_briefing import NeuroBriefing
from app.models.playbook_amendment import PlaybookAmendment
from app.models.workout_log import WorkoutLog
from app.models.workout_template import WorkoutTemplate

MODELS = (
    AiProvider,
    Agent,
    AgentRun,
    AgentReport,
    WorkoutTemplate,
    WorkoutLog,
    FoodEntry,
    JobRun,
    DomainDocument,
    DomainDocumentRevision,
    AgentProposal,
    NeuroBriefing,
    MemoryNote,
    FinanceCategory,
    FinanceMonthlyItem,
    FinanceTransaction,
    CarVehicle,
    CarEntry,
    CarLocationPing,
    CarTrip,
    Goal,
    ScheduleEvent,
    ScheduleNote,
    ChatMessage,
    ChatPendingAction,
    AgentInbox,
    CouncilSession,
    Project,
    ProjectDocument,
    Integration,
    PlaybookAmendment,
    Hunt,
    HuntEntry,
)


def _matches(row, clause) -> bool:
    """Evaluates the simple WHERE clauses the app uses: comparisons of a
    column (or lower(column)) with a value, IS [NOT], AND between them, and
    JSONB containment (@>)."""
    parts = getattr(clause, "clauses", None)
    if parts is not None:
        return all(_matches(row, part) for part in parts)
    left = getattr(clause, "left", None)
    if getattr(left, "name", None) == "lower":
        (column,) = left.clauses
        return getattr(row, column.key).lower() == clause.right.value
    key = getattr(left, "key", None)
    if key is None:
        return True
    actual = getattr(row, key, None)
    if clause.operator in (is_, is_not):
        wanted = {"true": True, "false": False}.get(str(clause.right).lower())
        return (actual is wanted) == (clause.operator is is_)
    expected = getattr(clause.right, "value", None)
    if getattr(clause.operator, "__name__", "") in ("contains_op", "startswith_op", "endswith_op"):
        text = str(actual or "")
        needle = str(expected or "")
        if clause.operator.__name__ == "contains_op":
            return needle in text
        if clause.operator.__name__ == "startswith_op":
            return text.startswith(needle)
        return text.endswith(needle)
    if getattr(clause.operator, "__name__", "") == "in_op":
        return actual in (expected or [])
    if getattr(clause.operator, "__name__", "") == "not_in_op":
        return actual not in (expected or [])
    if getattr(clause.operator, "opstring", None) == "@>":
        return isinstance(actual, dict) and expected.items() <= actual.items()
    return bool(clause.operator(actual, expected))


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalar_one(self):
        (value,) = self._rows
        return value

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self):
        self.store = {model: [] for model in MODELS}

    async def get(self, model, pk):
        for row in self.store.get(model, []):
            if row.id == pk:
                return row
        return None

    async def execute(self, stmt):
        table = stmt.get_final_froms()[0]
        model = next(model for model in MODELS if model.__tablename__ == table.name)
        rows = list(self.store[model])
        if stmt.whereclause is not None:
            rows = [row for row in rows if _matches(row, stmt.whereclause)]

        selected = list(stmt.selected_columns)
        if getattr(selected[0], "name", None) == "count":
            return FakeResult([len(rows)])
        if stmt._group_by_clauses:  # select(key, max(value)).group_by(key)
            key = stmt._group_by_clauses[0].key
            value = next(iter(selected[1].clauses)).key
            groups: dict = {}
            for row in rows:
                groups.setdefault(getattr(row, key), []).append(getattr(row, value))
            return FakeResult([(name, max(values)) for name, values in groups.items()])

        # Last sort key first: Python's sort is stable.
        for clause in reversed(stmt._order_by_clauses):
            column = getattr(clause, "element", clause)

            def sort_key(row, key=column.key):
                value = getattr(row, key)
                return (False,) if value is None else (True, value)

            rows.sort(key=sort_key, reverse=column is not clause)
        start = stmt._offset or 0
        stop = None if stmt._limit is None else start + stmt._limit
        return FakeResult(rows[start:stop])

    def add(self, obj) -> None:
        rows = self.store[type(obj)]
        if not any(row is obj for row in rows):
            rows.append(obj)
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        now = datetime.now(timezone.utc)
        for attr in ("created_at", "updated_at"):
            if hasattr(obj, attr) and getattr(obj, attr) is None:
                setattr(obj, attr, now)

    async def delete(self, obj) -> None:
        rows = self.store[type(obj)]
        self.store[type(obj)] = [row for row in rows if row is not obj]

    async def commit(self) -> None:
        return None

    async def flush(self) -> None:
        return None

    async def refresh(self, obj) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(timezone.utc)
