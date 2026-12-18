"""Entry clarifications (DOMAINS_PLAN Korak 11).

When a free-text entry (food text, a domain finance note, a car note)
sounds unsure, the owning sub-agent may ask ONE question in the main
chat instead of guessing — 'should I analyse this?', 'add it to the
calendar?', 'recurring or one-time?'. The answer becomes a rule in the
domain document, so the same ambiguity is not asked twice.

Gated twice: a cheap text heuristic first (no LLM call for ordinary
entries), then the agent itself decides whether the action is really
ambiguous. A failed clarification call never blocks the entry that
triggered it — it already saved.
"""

import json
import logging
import unicodedata

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.services import documents
from app.services.agent_engine import AgentEngine, AgentEngineError
from app.services.llm_router import LLMRouterError

logger = logging.getLogger(__name__)

_UNCERTAIN_MARKERS = (
    "ne znam",
    "nisam siguran",
    "nisam sigurna",
    "mozda",
    "da li",
    "treba li",
    "hoce li",
    "should i",
    "not sure",
    "unsure",
    "?",
)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def looks_uncertain(text: str) -> bool:
    folded = _fold(text or "")
    return any(marker in folded for marker in _UNCERTAIN_MARKERS)


class ClarifyEntryOut(BaseModel):
    needs_clarification: bool = False
    question: str | None = None
    proposed_rule: str | None = None


async def maybe_clarification(
    session: AsyncSession,
    agent: Agent | None,
    *,
    domain: str,
    title: str,
    context: dict,
    user_text: str,
) -> dict | None:
    """Return {agent_slug, question, title} when the owning agent wants
    to ask, else None. Never raises."""
    if agent is None or not looks_uncertain(user_text):
        return None
    doc = await documents.get_document(session, domain) if domain else None
    input_data: dict = {
        "context": context,
        "user_text": user_text,
        "domain_document": (
            documents.document_excerpt(doc.content_md, 6000)
            if doc is not None and doc.content_md.strip()
            else ""
        ),
    }
    try:
        run = await AgentEngine(session).run_agent(
            agent.slug,
            input_data,
            triggered_by="user",
            task="clarify_entry",
            json_mode=True,
            persist_input={
                "message": user_text[:500],
                "agent": agent.slug,
                "task": "clarify_entry",
                "context_title": title,
            },
        )
        out = ClarifyEntryOut.model_validate(
            json.loads((run.output_data or {}).get("result") or "")
        )
    except (LLMRouterError, AgentEngineError, ValueError, ValidationError) as exc:
        logger.warning("Clarification check failed for %s: %s", agent.slug, exc)
        return None
    if not out.needs_clarification or not (out.question or "").strip():
        return None
    return {
        "agent_slug": agent.slug,
        "question": out.question.strip(),
        "title": title,
    }
