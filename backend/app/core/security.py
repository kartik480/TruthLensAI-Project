"""Checks made on every request, before any body is read. There is no login: whoever can reach the API can use all of it."""

import time
from collections import deque

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.core.config import settings

HEADERS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
# shortcut: one limit shared by everyone, in memory; make it per user once accounts exist
_recent: deque[float] = deque()


def _refusal(request: Request) -> tuple[int, str] | None:
    if request.method in ("GET", "HEAD"):  # these change nothing, and other sites cannot read the answer without CORS
        return None
    # Browsers always name the calling site here; scripts such as curl send neither header.
    origin = request.headers.get("origin")
    if origin not in settings.allowed_origins if origin else request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
        return 403, "Requests from other websites are not allowed"
    if request.method != "POST":  # no route uses other methods
        return None
    length = request.headers.get("content-length", "")
    if not (length.isascii() and length.isdigit()):
        return 411, "Content-Length required"
    # Only uploads may be large: they go to disk, while any other body is read into memory.
    upload = request.headers.get("content-type", "").lower().startswith("multipart/form-data")
    limit = settings.max_request_mb if upload else min(1, settings.max_request_mb)
    if int(length) > limit * 1024 * 1024:
        return 413, f"Request exceeds {limit} MB"
    now = time.monotonic()
    while _recent and now - _recent[0] >= 60:
        _recent.popleft()
    if len(_recent) >= settings.max_posts_per_minute:
        return 429, "Too many requests. Wait a minute and try again"
    _recent.append(now)
    return None


async def guard(request: Request, call_next):
    if refused := _refusal(request):
        status, detail = refused
        response = JSONResponse({"detail": detail}, status, headers={"Retry-After": "60"} if status == 429 else None)
    else:
        response = await call_next(request)
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    return response


async def invalid_input(_: Request, exc: RequestValidationError):
    # The default answer repeats what was sent, which can be large or impossible to encode.
    return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, 422)


def ensure_room(db, id_column, *unfinished):
    """Refuse new background work while too much is waiting."""
    if db.scalar(select(func.count(id_column)).where(*unfinished)) >= settings.max_queued:
        raise HTTPException(429, "Too much work is waiting. Try again when some of it has finished", {"Retry-After": "60"})
