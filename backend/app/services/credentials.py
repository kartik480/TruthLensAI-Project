"""Reads C2PA Content Credentials and checks their signature. Offline, and never part of a verdict or of the fusion."""

import json
import logging
from functools import lru_cache
from pathlib import Path

import c2pa

log = logging.getLogger("uvicorn.error")

LISTS = Path(__file__).with_name("c2pa_trust")
AI_SOURCES = ("trainedAlgorithmicMedia", "compositeWithTrainedAlgorithmicMedia")
MAX_ITEMS = 20
REASONS = {
    "valid": "The signature is intact, the file matches it, and the signer is on the C2PA trust list. This shows who signed the file and that it has not changed since. It does not show that the content is true.",
    "invalid": "The file or its credentials changed after signing, or the signature is wrong. An ordinary edit in a program that does not support credentials can also cause this.",
    "missing": "The file carries no Content Credentials. Most files have none, and many websites remove them. This says nothing about whether the file is genuine.",
    "unsupported": "Content Credentials cannot be read from this type of file here. This says nothing about whether the file is genuine.",
    "untrusted": "The file matches its signature, but the signer is not on the C2PA trust list. Anyone can create such a signature, so the details below are unconfirmed.",
    "remote": "The credentials are stored online. This app does not fetch them, because the file could make it contact any address.",
    "unreadable": "The file has credential data that could not be read. It may be damaged or of a newer kind.",
    "failed": "The Content Credentials check did not finish. See the server log.",
}


@lru_cache(maxsize=1)
def _context():
    anchors = [
        {"trust_uri": f"local:{name}", "trust_kind": kind, "trust_anchors": (LISTS / f"{name}.pem").read_text(encoding="utf-8")}
        for name, kind in (("signers", "manifest"), ("timestamps", "tsa"))
    ]
    return c2pa.Context(c2pa.Settings.from_dict({
        "version": 1,
        # An uploaded file names these addresses, so none may be contacted.
        "verify": {"remote_manifest_fetch": False, "ocsp_fetch": False, "verify_trust": True, "verify_timestamp_trust": True},
        "core": {"allowed_network_hosts": []},
        "trust": {"anchors": anchors},
    }))


def _result(status: str, why: str | None = None, **details) -> dict:
    return {"status": status, "reason": REASONS[why or status], "library": f"c2pa {c2pa.sdk_version()}", **details}


def _text(value) -> str | None:
    return str(value)[:120] if value else None


def _details(store: dict) -> dict:
    """What the credentials state. The file's author wrote it, so its shape is not trusted."""
    active = store["manifests"][store["active_manifest"]]
    signature = active.get("signature_info") or {}
    tools = active.get("claim_generator_info") or []
    history = []
    for manifest in store["manifests"].values():
        for assertion in manifest.get("assertions", []):
            if str(assertion.get("label", "")).startswith("c2pa.actions"):
                history += [a for a in assertion["data"].get("actions", []) if isinstance(a, dict)]
    return {
        "signer": _text(signature.get("issuer")),
        "signed_at": _text(signature.get("time")),
        "tool": _text(tools[0].get("name") if tools else active.get("claim_generator")),
        "actions": [_text(a.get("action")) for a in history[:MAX_ITEMS]],
        "declares_ai": any(str(a.get("digitalSourceType", "")).endswith(AI_SOURCES) for a in history),
    }


def read(path: Path) -> dict:
    """status is valid, invalid, missing, unsupported or unverifiable."""
    try:
        with c2pa.Reader(path, context=_context()) as reader:
            state, store = reader.get_validation_state(), reader.get_validation_results()
            problems = [str(p["code"]) for p in store["activeManifest"]["failure"]][:MAX_ITEMS]
            details = _details(json.loads(reader.json())) | {"problems": problems}
    except c2pa.C2paError.ManifestNotFound:
        return _result("missing")
    except c2pa.C2paError.NotSupported:
        return _result("unsupported")
    except c2pa.C2paError as exc:
        return _result("unverifiable", "remote" if str(exc).startswith("Remote") else "unreadable")
    except Exception:  # the other findings are still useful without this one
        log.exception("Content Credentials check failed")
        return _result("unverifiable", "failed")
    if state == "Trusted":
        return _result("valid", **details)
    return _result("unverifiable", "untrusted", **details) if state == "Valid" else _result("invalid", **details)
