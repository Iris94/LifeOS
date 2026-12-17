"""Finance categories: fixed chart groups, data-driven detailed names.

Detailed categories are rows, not enums — manual entry creates them and
(deterministic) merchant keywords match them without any LLM. The agent
does not edit categories directly; later it will propose assignments and
new categories for approval in Briefing."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance_category import FinanceCategory
from app.services.finances.errors import FinanceValidationError

# (name, group, keywords, is_system)
SYSTEM_CATEGORIES: tuple[tuple[str, str, list[str], bool], ...] = (
    ("Income", "income", [], True),
    ("Uncategorized", "other", [], True),
    ("Groceries", "essential", ["LIDL", "MAXI", "BINGO", "DISKONT", "KONZUM", "AMKO", "CRVENA JABUKA", "VOLI"], True),
    ("Fuel & Car", "essential", ["PETROL", "NIS", "INA", "MOL", "OMV", "AC KRILA", "AUTO"], True),
    ("Home & Bills", "essential", ["ELEKTRO", "VODOVOD", "TOPLINA", "BH TELECOM", "MTEL", "ERONET", "TELEKOM", "A1"], True),
    ("Health", "essential", ["APOTEKA", "PHARMACY", "BOLNICA", "KLINIK"], True),
    ("Subscriptions", "subscriptions", ["SPOTIFY", "NETFLIX", "OPENCODE", "YOUTUBE", "APPLE.COM", "GOOGLE"], True),
    ("Coffee & Dining", "lifestyle", ["CAFFE", "CAFE", "KAFIC", "LOFT", "RESTORAN", "PIZZERIA", "BURGER", "KFC", "MCDONALD"], True),
    ("Shopping", "lifestyle", ["EBAY", "TEMU", "ALIEXPRESS", "ZARA", "H&M", "INTERSPORT"], True),
    ("Cash / ATM", "cash", ["BANKOMAT", "ATM", "ISPLATA"], True),
)


async def list_categories(session: AsyncSession) -> list[FinanceCategory]:
    result = await session.execute(select(FinanceCategory))
    rows = list(result.scalars().all())
    rows.sort(key=lambda c: (c.group, c.name.lower()))
    return rows


async def ensure_category(
    session: AsyncSession,
    name: str,
    group: str,
    keywords: list[str] | None = None,
    *,
    is_system: bool = False,
) -> FinanceCategory:
    cleaned = name.strip()
    if not cleaned:
        raise FinanceValidationError("Category name is required")
    existing = await list_categories(session)
    for category in existing:
        if category.name.lower() == cleaned.lower():
            return category
    category = FinanceCategory(
        name=cleaned[:64],
        group=group,
        merchant_keywords=[k.strip().upper() for k in (keywords or []) if k.strip()],
        is_system=is_system,
    )
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category


async def ensure_system_categories(session: AsyncSession) -> list[FinanceCategory]:
    for name, group, keywords, is_system in SYSTEM_CATEGORIES:
        await ensure_category(session, name, group, keywords, is_system=is_system)
    return await list_categories(session)


async def get_category(session: AsyncSession, category_id) -> FinanceCategory:
    categories = await list_categories(session)
    for category in categories:
        if category.id == category_id:
            return category
    from app.services.finances.errors import FinanceNotFoundError

    raise FinanceNotFoundError("Category not found")


async def match_category(
    session: AsyncSession, merchant: str, tx_type: str
) -> FinanceCategory:
    """Deterministic keyword match (longest keyword wins). Falls back to
    Income for income and Uncategorized for everything else."""
    categories = await ensure_system_categories(session)
    by_name = {c.name: c for c in categories}
    if tx_type == "income":
        return by_name["Income"]
    if tx_type == "atm_withdrawal":
        return by_name["Cash / ATM"]

    haystack = merchant.upper()
    best: FinanceCategory | None = None
    best_len = -1
    for category in categories:
        if category.name in ("Income", "Uncategorized"):
            continue
        for keyword in category.merchant_keywords or []:
            kw = str(keyword).upper()
            if kw and kw in haystack and len(kw) > best_len:
                best = category
                best_len = len(kw)
    return best or by_name["Uncategorized"]
