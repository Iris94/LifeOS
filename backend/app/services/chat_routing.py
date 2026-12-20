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
        "hoću da", "hocu da", "želim da", "zelim da", "plan mi je",
    ),
    "schedule": (
        "datum", "rođendan", "rodend", "rodjen", "podsjet", "kalendar",
        "zakaz", "termin", "kada", "birthday", "reminder", "schedule",
    ),
}


def _scores(message: str) -> dict[str, int]:
    text = message.lower()
    return {
        domain: sum(1 for stem in stems if stem in text)
        for domain, stems in _DOMAIN_KEYWORDS.items()
    }


def route_domain(message: str) -> str | None:
    """The single best-matching domain, or None when nothing clearly wins."""
    scores = _scores(message)
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_domain, top_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    if top_score >= 1 and top_score > runner_up:
        return top_domain
    return None


# Domains whose delegated turn can also APPLY the requested action
# (goal capture, calendar edits) instead of only summarising.
ACTIONABLE_DOMAINS = ("goals", "schedule")


def actionable_tied_domains(message: str) -> list[str]:
    """Top-tied domains to delegate to, for messages that ask for two
    things at once ("mami rođendan 20. februara, odvoji 100 KM kao goal",
    "goal da dobijem 5 kg mišića").

    Goals leads whenever it is part of the top tie — goal capture is an
    action, the other tied domain still answers as a summary. A tie
    without goals (e.g. body vs finances) stays a plain Neuro answer.
    """
    scores = _scores(message)
    top_score = max(scores.values(), default=0)
    if top_score < 1:
        return []
    tied = {domain for domain, score in scores.items() if score == top_score}
    if len(tied) > 1 and "goals" in tied:
        return ["goals"] + [
            domain for domain in _DOMAIN_KEYWORDS if domain in tied and domain != "goals"
        ]
    return []
