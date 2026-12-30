"""What a file says about its own origin, compared with the claim. Everything here is a lead, never proof."""

import logging
import math
import re
from datetime import timezone

import av
from PIL import ExifTags, Image
from sqlalchemy import select

from app.database.models import Evidence, Investigation
from app.models.image.understanding import claim_years
from app.services.claims import research
from app.services.uploads import evidence_path

log = logging.getLogger("uvicorn.error")

# "The tower was built in 1889" does not date the photo; "this photo shows ... in 1889" does.
ABOUT_PICTURE = re.compile(r"\b(photo\w*|picture\w*|image|footage|video|shows?|showing|taken|captured|pictured|seen here)\b", re.I)
TOLERANCE_KM = {"city": 60, "landmark": 30, "adm2nd": 150, "adm1st": 500}


def _gps(path) -> tuple[float, float] | None:
    with Image.open(path) as image:
        gps = image.getexif().get_ifd(ExifTags.IFD.GPSInfo)
    try:
        lat, lon = (sum(float(v) / 60**i for i, v in enumerate(gps[tag])) for tag in (2, 4))
        point = (-lat if gps.get(1) == "S" else lat, -lon if gps.get(3) == "W" else lon)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return point if all(map(math.isfinite, point)) and point != (0.0, 0.0) else None


def _distance_km(a, b) -> float:
    (la1, lo1), (la2, lo2) = (tuple(map(math.radians, p)) for p in (a, b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def _place(name: str) -> tuple[tuple[float, float], str] | None:
    """Coordinates and kind of a named place from Wikipedia. Only the name from the claim is sent, never the photo's position."""
    if research.provider_config().get("wikipedia") != "enabled":
        return None
    pages = research._wiki_get({"action": "query", "prop": "coordinates", "coprop": "type", "titles": name, "redirects": 1})["query"]["pages"]
    page = next(iter(pages.values() if isinstance(pages, dict) else pages), {})
    where = (page.get("coordinates") or [None])[0]
    return ((where["lat"], where["lon"]), where.get("type") or "") if where else None


def check_date(claim: str, taken: str | None) -> dict:
    years = claim_years(claim)
    if not years:
        return {"status": "not_applicable", "reason": "The claim names no year."}
    if not (match := re.match(r"(\d{4}):\d\d:\d\d", taken or "")):
        return {"status": "not_checkable", "reason": "The file has no camera capture date."}
    year, named = int(match[1]), ", ".join(map(str, years))
    if year in years:
        return {"status": "consistent", "reason": f"The camera date is in {year}, which the claim names. Camera dates can be edited."}
    if year < min(years):
        return {"status": "possible_mismatch", "reason": f"The camera date is in {year}, before the year in the claim ({named}). Camera clocks can be wrong."}
    if ABOUT_PICTURE.search(claim):
        return {"status": "possible_mismatch", "reason": f"The camera date is in {year}, but the claim about this picture names {named}. Camera clocks can be wrong."}
    return {"status": "unclear", "reason": f"The camera date is in {year} and the claim names {named}, but that year may not refer to the picture."}


def check_place(places: list[str], gps: tuple[float, float] | None) -> dict:
    if not places:
        return {"status": "not_applicable", "reason": "The claim names no place."}
    if not gps:
        return {"status": "not_checkable", "reason": "The file has no GPS position. The picture alone cannot confirm a place."}
    results, failed = [], False
    for name in places[:3]:
        try:
            found = _place(name)
        except Exception:
            log.warning("Place lookup failed", exc_info=True)
            found, failed = None, True
        if found and (limit := TOLERANCE_KM.get(found[1])):
            distance = _distance_km(gps, found[0])
            if distance <= limit:
                return {"status": "consistent", "reason": f"The file's GPS position is within {limit} km of {name}. GPS data can be edited."}
            results.append(f"about {round(distance):,} km from {name}")
    if results:
        return {"status": "possible_mismatch", "reason": f"The file's GPS position is {'; '.join(results)}. GPS data can be edited, and the claim may name other places."}
    if failed:
        return {"status": "not_checkable", "reason": "The named place could not be looked up, because Wikipedia did not answer."}
    return {"status": "not_checkable", "reason": "The named place could not be located precisely enough to compare."}


def inspect(db, evidence: Evidence, claims: list[dict]) -> dict:
    """claims: [{"id", "text", "places"}]"""
    findings = (evidence.analysis.findings if evidence.analysis else None) or {}
    path, taken, gps, facts, notes = evidence_path(evidence), None, None, {}, []
    if evidence.kind == "image":
        exif = findings.get("metadata", {}).get("exif", {})
        taken, facts = exif.get("DateTimeOriginal"), {k: v for k, v in exif.items() if k in ("Make", "Model", "Software", "DateTimeOriginal", "DateTime", "GPS")}
        notes = [n["text"] for n in findings.get("metadata", {}).get("notes", []) if n["level"] == "notable"]
        gps = _gps(path)
    else:
        with av.open(str(path)) as container:
            tags = {k.lower(): str(v)[:200] for k, v in container.metadata.items()}
        facts = {k: tags[k] for k in ("creation_time", "encoder", "date", "title") if k in tags}
    seen = db.execute(
        select(Investigation.id, Investigation.created_at).join(Evidence, Evidence.investigation_id == Investigation.id)
        .where(Evidence.sha256 == evidence.sha256, Investigation.id != evidence.investigation_id)
        .distinct().order_by(Investigation.created_at).limit(5)
    ).all()
    return {
        "evidence_id": evidence.id, "kind": evidence.kind, "filename": evidence.filename, "sha256": evidence.sha256,
        "metadata": facts, "notes": notes, "capture_date": taken,
        "seen_in": [{"investigation_id": i, "created_at": c.replace(tzinfo=timezone.utc).isoformat()} for i, c in seen],
        "claim_checks": [
            {"claim_id": c["id"], "date": check_date(c["text"], taken), "place": check_place(c["places"], gps)} for c in claims
        ] if evidence.kind == "image" else [],
    }
