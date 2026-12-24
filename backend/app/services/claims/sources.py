"""Source assessment: transparent indicators per source, no single invented reliability score."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TIERS = json.loads(Path(__file__).with_name("source_tiers.json").read_text(encoding="utf-8"))
PRIMARY = {"official", "peer_reviewed"}
STRONG = PRIMARY | {"fact_checker", "established_news"}
# Publishers whose evidence can count towards an outcome; Wikipedia has its own provider. Suffixes such as .gov are left
# out because searching all of them returns junk pages on minor government sites.
SEARCH_DOMAINS = [
    d for tier, spec in TIERS["tiers"].items() if tier in STRONG | {"reference"} for d in spec["domains"] if d != "wikipedia.org"
]
SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "or", "ne", "go", "govt", "nic"}
LIMITATIONS = {
    "fact_checker": "Reviews a claim that may differ in wording or scope from the one checked here.",
    "established_news": "Secondary report; it may repeat another outlet or an official statement.",
    "reference": "Tertiary source that anyone can edit; check the sources it cites.",
    "preprint": "Not peer reviewed.",
    "user_generated": "User-generated content; the author's identity and accuracy are unverified.",
    "unknown": "Publisher is not on the reviewed list, so its identity and standards are unverified.",
}


def normalize_url(url: str) -> str:
    """Same document, same key: https, no www, no fragment, no tracking parameters, no trailing slash."""
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(("utm_", "fbclid", "gclid"))])
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", query, ""))


def hostname(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def registered_domain(host: str) -> str:
    # shortcut: approximates the public suffix list for common country domains, add tldextract if this misgroups
    labels = host.split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def tier_of(host: str) -> tuple[str, str]:
    best = ("unknown", "Publisher is not on the reviewed list", 0)
    for tier, spec in TIERS["tiers"].items():
        for domain in spec["domains"]:
            if (host == domain or host.endswith("." + domain)) and len(domain) > best[2]:
                best = (tier, spec["reason"], len(domain))
        for suffix in spec["suffixes"]:
            if host.endswith(suffix) and len(suffix) > best[2]:
                best = (tier, spec["reason"], len(suffix))
    return best[0], best[1]


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z"):
        try:
            parsed = datetime.strptime(value.strip(), fmt)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", value)
    return datetime(*map(int, match.groups()), tzinfo=timezone.utc) if match else None


def assess(url: str, published_at: str | None, date_kind: str | None, now: datetime | None = None) -> dict:
    host = hostname(url)
    tier, reason = tier_of(host)
    domain = registered_domain(host)
    limitations = [LIMITATIONS[tier]] if tier in LIMITATIONS else []
    date = parse_date(published_at)
    if not published_at:
        limitations.append("No publication date was provided, so how current it is cannot be judged.")
    elif date_kind == "last edited":
        limitations.append("The date is the last edit, not when the information was first published.")
    elif date and (now or datetime.now(timezone.utc)).year - date.year >= 5:
        limitations.append(f"Published in {date.year}; newer information may exist.")
    return {
        "tier": tier,
        "tier_reason": reason,
        "publisher_known": tier != "unknown",
        "primary": tier in PRIMARY,
        "strong": tier in STRONG,
        "domain": TIERS["same_publisher"].get(domain, domain),
        "limitations": limitations,
        "tiers_version": TIERS["version"],
    }
