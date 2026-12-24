"""Turning a hunt's parameters into searches, and results into identities.

Templates are deterministic Python: the hunt's kind, keywords,
geography, sources and freshness window become queries. An agent call
may add at most two refined queries on top (see work.py); everything
executed still goes through services/research.py, with its privacy
filter and daily provider caps.
"""

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.models.hunt import Hunt
from app.services.research import MAX_RESULT_CHARS, SearchQuery

_KIND_TERMS = {
    "job": "job vacancy hiring now",
    "freelance": "freelance contract remote",
    "offer": "offer pricing plans",
    "deal": "discount deal sale",
    "provider": "pricing plans comparison",
    "custom": "",
}

_TRACKING_PARAMS = (
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "ref", "ref_src", "source", "trk", "trackingId",
)


def template_queries(hunt: Hunt, cap: int) -> list[SearchQuery]:
    """Base queries from the hunt's parameters, most specific first."""
    words = " ".join(hunt.keywords or []).strip()
    if not words:
        words = hunt.title.strip()
    terms = _KIND_TERMS.get(hunt.kind, "")
    geo = (hunt.geography or "").strip()
    if hunt.kind == "client":
        # Every keyword is a different sort of organisation, so each gets its
        # own search, and of any age: a club's contact page is never news.
        return [
            SearchQuery(
                query=" ".join(part for part in (word, geo, "contact email") if part)[:200],
                max_results=6,
                domains=(hunt.include_domains or [])[:10],
            )
            for word in (hunt.keywords or [hunt.title.strip()])[:cap]
        ]
    base = " ".join(part for part in (words, terms, geo) if part).strip()
    queries: list[SearchQuery] = []
    if base:
        queries.append(
            SearchQuery(query=base[:200], max_results=8, days=hunt.max_age_days or None)
        )
    for domain in (hunt.include_domains or [])[:2]:
        queries.append(
            SearchQuery(
                query=base[:200],
                max_results=6,
                days=hunt.max_age_days or None,
                domains=[domain],
            )
        )
    if not queries and words:
        queries.append(SearchQuery(query=words[:200], max_results=8, days=hunt.max_age_days or None))
    return queries[:cap]


def canonical_url(url: str) -> str:
    """The same page found through different trackers is one result."""
    parsed = urlparse((url or "").strip())
    scheme = (parsed.scheme or "https").lower()
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parsed.port}" if parsed.port and parsed.port not in (80, 443) else ""
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    params = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in _TRACKING_PARAMS
    ]
    params.sort()
    return urlunparse((scheme, f"{host}{port}", path, "", urlencode(params), ""))


def url_hash(url: str) -> str:
    return hashlib.sha256(canonical_url(url).encode("utf-8")).hexdigest()


def fingerprint(title: str, org: str) -> str:
    """Secondary identity: the same opening syndicated across boards."""
    text = re.sub(r"\s+", " ", f"{org} {title}".lower()).strip()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_excluded(hunt: Hunt, title: str, snippet: str) -> bool:
    haystack = f"{title} {snippet}".lower()
    return any(term.lower() in haystack for term in (hunt.exclude_terms or []) if term.strip())


def source_domain(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def clean_snippet(text: str) -> str:
    return " ".join((text or "").split())[:MAX_RESULT_CHARS]
