"""Minimal in-memory async session fake for API tests (no real database)."""

from datetime import datetime, timezone
from uuid import uuid4

from app.models.agent import Agent
from app.models.agent_report import AgentReport
from app.models.agent_run import AgentRun
from app.models.ai_provider import AiProvider

MODELS = (AiProvider, Agent, AgentRun, AgentReport)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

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
        entity = stmt.column_descriptions[0]["entity"]
        rows = list(self.store.get(entity, []))
        whereclause = stmt.whereclause
        if whereclause is not None:
            left = getattr(whereclause, "left", None)
            right = getattr(whereclause, "right", None)
            key = getattr(left, "key", None)
            value = getattr(right, "value", None)
            if key is not None:
                rows = [row for row in rows if getattr(row, key, None) == value]
        return FakeResult(rows)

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

    async def refresh(self, obj) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(timezone.utc)
