"""Evidence retrieval from configurable providers. Returns only what the provider returned; nothing is filled in.

wikipedia   MediaWiki API, no key. Passages come from the article text.
web         Tavily search API, needs TRUTHLENS_TAVILY_API_KEY. Passages are the excerpts Tavily returns.
fact_check  Google Fact Check Tools API, needs TRUTHLENS_GOOGLE_FACTCHECK_API_KEY. Published ClaimReview ratings.
"""

import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

import httpx

from app.core.config import settings
from app.services.claims import sources

USER_AGENT = "TruthLensAI/0.3 (claim research prototype)"
MAX_RATE_LIMIT_WAIT_S = 60
REFUTE = " fact check"
ENV = {"web": "TRUTHLENS_TAVILY_API_KEY", "fact_check": "TRUTHLENS_GOOGLE_FACTCHECK_API_KEY"}


class ProviderError(Exception):
    """A provider answered, but not with usable data."""


@dataclass
class Hit:
    provider: str
    url: str
    title: str
    publisher: str | None
    published_at: str | None
    date_kind: str | None  # published / last edited / reviewed
    source_type: str  # encyclopedia / web / fact_check
    passages: list[str]
    rating: str | None = None
    reviewed_claim: str | None = None
    queries: list[str] = field(default_factory=list)


def _client() -> httpx.Client:
    # No redirects: httpx would forward the X-Goog-Api-Key header to another host.
    return httpx.Client(timeout=settings.research_timeout_s, headers={"User-Agent": USER_AGENT})


def _key(secret) -> str | None:
    value = secret.get_secret_value().strip() if secret else ""
    return value or None


def provider_config() -> dict[str, str]:
    """enabled, disabled, or not_configured (enabled but missing its key)."""
    keys = {"wikipedia": "keyless", "web": _key(settings.tavily_api_key), "fact_check": _key(settings.google_factcheck_api_key)}
    return {
        name: "disabled" if name not in settings.research_providers else "enabled" if keys[name] else "not_configured"
        for name in keys
    }


def chunk(text: str, sentences: int = 3, max_chars: int = 1200) -> list[str]:
    """Split text into passages of a few sentences, small enough for the stance model."""
    out = []
    for paragraph in re.split(r"\n\s*\n|\n(?==)", text):
        paragraph = paragraph.strip()
        if len(paragraph) < 40 or paragraph.startswith("="):
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", paragraph)
        for i in range(0, len(parts), sentences):
            out.append(" ".join(parts[i : i + sentences])[:max_chars])
    return out


def _wiki_get(params: dict) -> dict:
    # Wikimedia answers httpx with 403 even with a valid User-Agent (urllib and curl get 200), so use the stdlib here.
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=settings.research_timeout_s) as response:
        return json.load(response)


def wikipedia(query: str) -> list[Hit]:
    results = _wiki_get({"action": "query", "list": "search", "srsearch": query, "srlimit": 3}).get("query", {}).get("search")
    if results is None:
        raise ProviderError("unexpected Wikipedia search response")
    hits = []
    for result in results:
        [data] = _wiki_get({
            "action": "query", "prop": "extracts|info", "inprop": "url", "explaintext": 1, "redirects": 1,
            "titles": result["title"],
        })["query"]["pages"]
        text = data.get("extract") or ""
        if not text or "fullurl" not in data:
            continue
        hits.append(Hit(
            provider="wikipedia", url=data["fullurl"], title=data["title"], publisher="Wikipedia",
            published_at=result.get("timestamp"), date_kind="last edited", source_type="encyclopedia",
            passages=chunk(text[:60_000]),
        ))
    return hits


def web(query: str) -> list[Hit]:
    key = _key(settings.tavily_api_key)
    body = {"query": query[:400], "search_depth": "basic", "max_results": settings.results_per_query}
    if not query.endswith(REFUTE):  # the refutation query stays open to the whole web
        body["include_domains"] = sources.SEARCH_DOMAINS
    with _client() as client:
        response = client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {key}"},
            json=body,
        )
        response.raise_for_status()
        results = response.json().get("results")
    if results is None:
        raise ProviderError("unexpected Tavily response")
    return [
        Hit(
            provider="web", url=r["url"], title=r.get("title") or r["url"], publisher=None,
            published_at=r.get("published_date"), date_kind="published" if r.get("published_date") else None,
            source_type="web", passages=chunk(r["content"]) or [r["content"][:1200]],
        )
        for r in results if r.get("url") and r.get("content")
    ]


def fact_check(query: str) -> list[Hit]:
    key = _key(settings.google_factcheck_api_key)
    with _client() as client:
        response = client.get(
            "https://factchecktools.googleapis.com/v1alpha1/claims:search",
            params={"query": query[:400], "languageCode": "en", "pageSize": settings.results_per_query},
            headers={"X-Goog-Api-Key": key},
        )
        response.raise_for_status()
        claims = response.json().get("claims", [])
    hits = []
    for claim in claims:
        for review in claim.get("claimReview", []):
            if not review.get("url"):
                continue
            rating = review.get("textualRating")
            hits.append(Hit(
                provider="fact_check", url=review["url"], title=review.get("title") or claim.get("text", review["url"]),
                publisher=(review.get("publisher") or {}).get("name"), published_at=review.get("reviewDate"),
                date_kind="reviewed" if review.get("reviewDate") else None, source_type="fact_check",
                passages=[claim.get("text", "")] if claim.get("text") else [],
                rating=rating, reviewed_claim=claim.get("text"),
            ))
    return hits


PROVIDERS = {"wikipedia": wikipedia, "web": web, "fact_check": fact_check}


def keyword_query(claim: dict) -> str:
    """Entities first, then the remaining content words: full sentences search poorly on Wikipedia."""
    names = [e["text"] for e in claim["entities"] if e["group"] not in ("numbers",)]
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", claim["text"]) if not any(w in n for n in names)]
    return " ".join(dict.fromkeys(names + words))[:300]


def queries_for(provider: str, claim: dict) -> list[str]:
    text = claim["text"][:400]
    # The first web query searches recognised publishers. The second looks for refutations, so the search is not only for confirmation.
    return {"wikipedia": [keyword_query(claim)], "web": [text, text + REFUTE], "fact_check": [text]}[provider]


def _call(name: str, query: str) -> list[Hit]:
    """Run one query; when the provider says 429, wait as long as it asks (bounded) and try once more."""
    try:
        return PROVIDERS[name](query)
    except (httpx.HTTPStatusError, urllib.error.HTTPError) as exc:
        code, headers = (exc.response.status_code, exc.response.headers) if isinstance(exc, httpx.HTTPStatusError) else (exc.code, exc.headers or {})
        wait = headers.get("Retry-After") or "5"
        if code != 429 or not wait.isdigit() or int(wait) > MAX_RATE_LIMIT_WAIT_S:
            raise
        time.sleep(int(wait))
        return PROVIDERS[name](query)


def search(claim: dict) -> tuple[list[Hit], dict[str, str]]:
    """Run every enabled provider. Status per provider: ok, no_results, not_configured, disabled, timeout, error: ..."""
    status, hits = {}, []
    for name, state in provider_config().items():
        if state != "enabled":
            status[name] = state
            continue
        found = []
        try:
            for query in queries_for(name, claim):
                for hit in _call(name, query):
                    hit.queries.append(query)
                    found.append(hit)
            status[name] = "ok" if found else "no_results"
        except (httpx.TimeoutException, TimeoutError, socket.timeout):
            status[name] = "timeout"
        except httpx.HTTPStatusError as exc:
            status[name] = f"error: HTTP {exc.response.status_code}"
        except urllib.error.HTTPError as exc:
            status[name] = f"error: HTTP {exc.code}"
        except urllib.error.URLError as exc:
            status[name] = "timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout)) else "error: URLError"
        # Dropped connections and responses of an unexpected shape fail this provider only, not the whole claim.
        except (httpx.HTTPError, http.client.HTTPException, OSError, ProviderError, ValueError, LookupError, TypeError, AttributeError) as exc:
            status[name] = f"error: {type(exc).__name__}"
        hits += found  # partial results from a provider that failed midway are kept and the failure recorded
    return hits, status
