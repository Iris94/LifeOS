"""Deterministic chat routing: which domain (if any) a Neuro message is
about. Keyword stems in Bosnian/English; a clear winner over the runner-up
delegates, anything ambiguous stays a plain Neuro answer. No LLM call is
spent on routing."""

# Domain -> keyword stems (matched as substrings of the lowercased message).
_DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "body": (
        "trenin", "vježb", "vjezba", "hran", "kalorij", "protein",
        "mišić", "misic", "kardio", "trčan", "trcan", "spavan",
        "workout", "exercise", "food", "diet", "muscle",
    ),
    "finances": (
        "novac", "troš", "tros", "račun", "racun", "plać", "plac",
        "budžet", "budzet", "ušted", "usted", "prihod", "rashod",
        "kredit", "dug", "cijena", "cena", "money", "cost", "price",
        "subscription", "pretplat",
    ),
    "car": (
        "auto", "registra", "goriv", "kilomet", "motor", "gume",
        "servis", "vožn", "vozn", "car ", "drive", "driving", "fuel",
    ),
    "goals": (
        "cilj", "kupiti", "želim kup", "zelim kup", "uštedjeti za",
        "ustedjeti za", "postići", "postici", "goal",
    ),
    "schedule": (
        "datum", "rođendan", "rodend", "podsjet", "kalendar",
        "zakaz", "termin", "kada", "birthday", "reminder", "schedule",
    ),
}


def route_domain(message: str) -> str | None:
    """The single best-matching domain, or None when nothing clearly wins."""
    text = message.lower()
    scores = {
        domain: sum(1 for stem in stems if stem in text)
        for domain, stems in _DOMAIN_KEYWORDS.items()
    }
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_domain, top_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    if top_score >= 1 and top_score > runner_up:
        return top_domain
    return None
