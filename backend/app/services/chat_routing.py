"""Deterministic chat routing: which domain (if any) a Neuro message is
about. Keyword stems in Bosnian/English; a clear winner over the runner-up
delegates, an exact tie delegates the tied domains (max two), anything
else stays a plain Neuro answer. No LLM call is spent on routing."""

import re

_MONTH_NAMES = (
    "januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust",
    "septembar", "oktobar", "novembar", "decembar",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
)
_DATE_RE = re.compile(r"\b(\d{1,2})\.\s*(\d{1,2})\b")
# Word-start match for stems: a stem only counts at the start of a word
# (so "gum" hits "guma/gume" but not "argument", "auto" hits "auta" but
# not "automatski" mid-word... it is a prefix stem by design).
_STEM_RE: dict[str, list[re.Pattern]] = {}
_MONTH_RE = re.compile(
    r"(?<![a-zčćđšž])(?:may(?![a-zčćđšž])|"
    + "|".join(m for m in _MONTH_NAMES if m != "may")
    + ")"
)

# Domain -> keyword stems (matched as substrings of the lowercased message).
_DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "body": (
        "trenin", "train", "vježb", "vjezba", "hran", "kalorij", "protein",
        "mišić", "misic", "kardio", "trčan", "trcan", "spavan",
        "workout", "exercise", "food", "diet", "muscle",
    ),
    "finances": (
        "novac", "troš", "tros", "račun", "racun", "plać", "plac",
        "budžet", "budzet", "ušted", "usted", "prihod", "rashod",
        "kredit", "dug", "cijena", "cena", "money", "cost", "price",
        "subscription", "pretplat", "odvoj", "poklon", "gift",
    ),
    "car": (
        "auto", "vozil", "registra", "goriv", "kilomet", "motor", "gum",
        "servis", "vožn", "vozn", "car ", "drive", "driving", "fuel",
    ),
    "goals": (
        "cilj", "kupiti", "želim kup", "zelim kup", "uštedjeti za",
        "ustedjeti za", "postići", "postici", "goal",
        "hoću da", "hocu da", "želim da", "zelim da", "plan mi je",
        "odvoj",
    ),
    "schedule": (
        "datum", "rođendan", "rodend", "rodjen", "podsjet", "kalendar",
        "zakaz", "termin", "kada", "birthday", "reminder", "schedule",
    ),
    "projects": (
        "projek", "project", "repozit", "repositor", "github", "arhitektur",
        "architectur",
        "specifikacij", "aplikacij", "backend", "frontend", "commit",
        "ideja za app", "ideju za app", "programira",
    ),
    "hunt": (
        "hunt", "huntaj", "u lov", "lovim", "loviš", "lovis",
        "potraži mi", "potrazi mi", "nađi mi", "nadi mi", "pronađi mi",
        "pronadi mi", "popusti", "ponude za posao", "tražim posao",
        "trazim posao", "freelance", "klijen",
    ),
}


for _domain, _stems in _DOMAIN_KEYWORDS.items():
    _STEM_RE[_domain] = [
        re.compile(r"(?<![a-zčćđšž])" + re.escape(stem)) for stem in _stems
    ]


# "Find me clients / jobs / offers": a search for the hunt agent, however the
# rest of the sentence is worded. First person ("da nađem") is a plan of the
# user's own, so it is left out.
_HUNT_REQUEST_RE = re.compile(
    r"(?<![a-zčćđšž])(?:"
    r"(?:pro)?na(?:đ|dj|d)(?:i|eš|es|ite|ete)"
    r"|(?:po|is|pre)tra[žz](?:i|iš|is|ite)"
    r"|tra[žz](?:i|iš|is|ite)\s+(?:mi|nam)"
    r"|find|search|look\s+for"
    r")(?![a-zčćđšž])[^.!?\n]{0,120}?(?<![a-zčćđšž])(?:"
    r"klijen|kup(?:ac|c)|posao|poslov(?!n)|oglas|dobavlja[čc]|sponzor|ponud|popust"
    r"|freelanc|client|customer|leads|prospect|jobs?(?![a-z])|supplier|deals"
    r")"
)
_NAMES_A_GOAL_RE = re.compile(r"(?<![a-zčćđšž])(?:cilj|goal)")


def _scores(message: str) -> dict[str, int]:
    text = message.lower()
    scores = {
        domain: sum(1 for pattern in patterns if pattern.search(text))
        for domain, patterns in _STEM_RE.items()
    }
    # A concrete calendar date (day.month or a month name) is a schedule
    # signal on its own: "18. februara moram kupiti..." mentions a date
    # no keyword stem covers. +1 only — a domain keyword on top of it
    # still wins outright, and a pure finance sentence mentioning a past
    # date lands in a tie (both delegated) rather than a misroute.
    # Month names match at word start as prefixes (februara, martu...)
    # except "may", which must be a whole word (not "maybe").
    has_day_month = any(
        1 <= int(day) <= 31 and 1 <= int(month) <= 12
        for day, month in _DATE_RE.findall(text)
    )
    if has_day_month or _MONTH_RE.search(text):
        scores["schedule"] = scores.get("schedule", 0) + 1
    if _HUNT_REQUEST_RE.search(text):
        scores["hunt"] += 2
        # "Hoću da mi nađeš..." is an order for a search, not a goal.
        if not _NAMES_A_GOAL_RE.search(text):
            scores["goals"] = 0
    return scores


def route_domain(message: str) -> str | None:
    """The single best-matching domain, or None when nothing clearly wins."""
    scores = _scores(message)
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_domain, top_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    if top_score >= 1 and top_score > runner_up:
        return top_domain
    return None


def tied_domains(message: str, limit: int = 2) -> list[str]:
    """Top-tied domains when no single winner emerges: delegate them
    (max ``limit``, in definition order) instead of answering from
    documents alone — Neuro reconciles the summaries, and the live
    facts of a delegated agent outrank stale document excerpts."""
    scores = _scores(message)
    top = max(scores.values(), default=0)
    if top < 1:
        return []
    tied = [
        domain
        for domain in _DOMAIN_KEYWORDS
        if scores.get(domain, 0) == top
    ]
    return tied[:limit] if len(tied) > 1 else []


# Words in a title that say nothing about which project it is.
_COMMON_TITLE_WORDS = {
    "tracker", "website", "rework", "manager", "system", "personal", "mobile",
    "aplikacija", "stranica", "sistem", "novi", "nova",
}


def _plain(text: str) -> str:
    return f" {' '.join(re.findall(r'[^\W_]+', text.lower()))} "


def names_project(message: str, titles: list[str]) -> str | None:
    """How a message names one of the user's projects: ``"title"`` for the
    whole title, ``"word"`` for a telling word of it, else None."""
    text = _plain(message)
    word_hit = False
    for title in titles:
        plain = _plain(title)
        if len(plain.strip()) >= 3 and plain in text:
            return "title"
        # The start of a word is enough: "Tetrisu", "Tetrisom".
        word_hit = word_hit or any(
            f" {word}" in text
            for word in plain.split()
            if len(word) >= 5 and word not in _COMMON_TITLE_WORDS
        )
    return "word" if word_hit else None


# Domains whose delegated turn can also APPLY the requested action
# (goal capture, calendar edits) instead of only summarising.
ACTIONABLE_DOMAINS = ("goals", "schedule")


def actionable_tied_domains(message: str) -> list[str]:
    """Domains to delegate to for a multi-domain message that mentions
    goals ("mami rođendan 20. februara, odvoji 100 KM kao goal",
    "odvoji 50 za poklon", "goal da dobijem 5 kg mišića").

    Goals leads whenever it scores at all alongside another domain —
    goal capture is an action, the other mentioned domains still get
    their turn (Herald enters the date, Ledger plans the savings)
    instead of being dropped by the single-winner route just because
    goals scored higher. A multi-domain message without goals (e.g.
    body vs finances) keeps the plain single-winner/tie behaviour.
    """
    scores = _scores(message)
    if scores.get("goals", 0) < 1:
        return []
    others = [
        domain
        for domain in _DOMAIN_KEYWORDS
        if domain != "goals" and scores[domain] >= 1
    ]
    return ["goals"] + others if others else []
