import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.services.llm_router import LLMRouter


class AgentEngineError(RuntimeError):
    """Agent configuration problem (missing/inactive agent, missing spec)."""


class AgentNotFoundError(AgentEngineError):
    pass


class AgentInactiveError(AgentEngineError):
    pass


class AgentEngine:
    """Runs an agent-as-data row: loads its Markdown spec, calls the LLM
    through LLMRouter and logs every execution in agent_runs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_agent(self, slug: str) -> Agent:
        result = await self._session.execute(select(Agent).where(Agent.slug == slug))
        agent = result.scalars().first()
        if agent is None:
            raise AgentNotFoundError(f"Agent '{slug}' not found")
        if not agent.is_active:
            raise AgentInactiveError(f"Agent '{slug}' is inactive")
        return agent

    def _load_spec(self, agent: Agent) -> str:
        settings = get_settings()
        stored = Path(agent.md_spec_path)
        candidates = [
            settings.agents_specs_dir.parent / stored,
            settings.agents_specs_dir / stored,
            settings.agents_specs_dir / stored.name,
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8").strip()
        raise AgentEngineError(
            f"Spec file for agent '{agent.slug}' not found (md_spec_path={agent.md_spec_path})"
        )

    async def run_agent(
        self,
        slug: str,
        input_data: dict,
        triggered_by: str,
        parent_run_id: UUID | None = None,
    ) -> AgentRun:
        agent = await self.get_agent(slug)

        run = AgentRun(
            agent_id=agent.id,
            triggered_by=triggered_by,
            parent_run_id=parent_run_id,
            status="queued",
            input_data=input_data,
        )
        self._session.add(run)
        await self._session.commit()
        await self._session.refresh(run)

        try:
            run.status = "running"
            run.started_at = datetime.now(timezone.utc)
            await self._session.commit()

            spec = self._load_spec(agent)
            # Prompt-caching rule (spec 5.4): the static Markdown spec is the
            # system prefix; volatile context (input, timestamps) goes last.
            messages = [
                {"role": "system", "content": spec},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "input": input_data,
                            "now": datetime.now(timezone.utc).isoformat(),
                        },
                        ensure_ascii=False,
                    ),
                },
            ]

            router = LLMRouter(self._session)
            content, tokens_in, tokens_out, _model = await router.chat_completion(
                agent, messages
            )

            run.status = "done"
            run.output_data = {"result": content}
            run.tokens_in = tokens_in
            run.tokens_out = tokens_out
            run.finished_at = datetime.now(timezone.utc)
            run.error = None
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)[:2000]
            run.finished_at = datetime.now(timezone.utc)
            await self._session.commit()
            await self._session.refresh(run)
            raise

        await self._session.commit()
        await self._session.refresh(run)
        return run
