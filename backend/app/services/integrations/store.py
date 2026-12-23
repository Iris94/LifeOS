"""Connected outside services: one encrypted secret per kind.

The secret goes in and is only ever read here, by the adapters; no API
response carries it. Settings draws its form from ``KINDS``."""

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_api_key, encrypt_api_key
from app.models.integration import Integration
from app.services.finances.dates import local_today

# Daily search budgets per provider, enforced before each request (see
# services/research.py). Even 31 full days stay inside the free plans
# (checked 2026-12-23): Exa 40 x 31 x $0.007 = $8.68 of $10, Tavily
# 30 x 31 = 930 of 1000 credits.
SEARCH_LIMITS = {"exa": 40, "tavily": 30}


class IntegrationError(Exception):
    """A connection problem in words that are safe to show to the user."""


@dataclass(frozen=True)
class Kind:
    label: str
    secret_label: str
    help: str


KINDS: dict[str, Kind] = {
    "github": Kind(
        "GitHub",
        "Fine-grained personal access token",
        "Only for selected personal repositories. Repository permissions: "
        "Contents read and write, Metadata read.",
    ),
    "exa": Kind("Exa", "API key", "Web search for all agents. Asked first."),
    "tavily": Kind(
        "Tavily", "API key", "Web search in reserve, asked when Exa does not answer."
    ),
}


async def get_integration(session: AsyncSession, kind: str) -> Integration | None:
    result = await session.execute(select(Integration).where(Integration.kind == kind))
    return result.scalars().first()


async def list_integrations(session: AsyncSession) -> list[dict]:
    rows = {
        row.kind: row for row in (await session.execute(select(Integration))).scalars().all()
    }
    out = []
    today = local_today().isoformat()
    for key, kind in KINDS.items():
        row = rows.get(key)
        config = (row.config or {}) if row else {}
        limit = SEARCH_LIMITS.get(key)
        out.append(
            {
                "kind": key,
                "label": kind.label,
                "secret_label": kind.secret_label,
                "help": kind.help,
                "connected": row is not None,
                "status": row.status if row else "untested",
                "last_error": row.last_error if row else "",
                "last_tested_at": row.last_tested_at if row else None,
                "used_today": (
                    int(config.get("used", 0)) if limit and config.get("used_on") == today else 0
                )
                if limit
                else None,
                "daily_limit": limit,
            }
        )
    return out


async def save_secret(session: AsyncSession, kind: str, secret: str) -> Integration:
    row = await get_integration(session, kind)
    if row is None:
        row = Integration(kind=kind, config={}, status="untested", last_error="")
        session.add(row)
    row.secret_encrypted = encrypt_api_key(secret)
    row.status = "untested"
    row.last_error = ""
    row.last_tested_at = None
    row.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(row)
    return row


async def delete_integration(session: AsyncSession, kind: str) -> None:
    row = await get_integration(session, kind)
    if row is not None:
        await session.delete(row)
        await session.commit()


async def get_secret(session: AsyncSession, kind: str) -> str | None:
    row = await get_integration(session, kind)
    if row is None:
        return None
    try:
        return decrypt_api_key(row.secret_encrypted)
    except RuntimeError as exc:
        raise IntegrationError(
            f"The stored {KINDS[kind].label} secret cannot be decrypted (check FERNET_KEY)"
        ) from exc


async def mark(session: AsyncSession, kind: str, error: str = "") -> None:
    """Remembers whether the service answered; an empty error means it did."""
    row = await get_integration(session, kind)
    if row is None:
        return
    row.status = "error" if error else "ok"
    row.last_error = error[:1000]
    row.last_tested_at = datetime.now(timezone.utc)
    await session.commit()
