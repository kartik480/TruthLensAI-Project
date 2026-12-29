import tempfile
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agents import workflow
from app.api import claims, health, investigations, runs
from app.core.config import settings
from app.database.models import Base
from app.database.session import engine
from app.models.image import detector
from app.models.text import nlp
from app.services import analysis
from app.services.claims import pipeline as claim_pipeline

# Large uploads spool to disk while parsing; keep them on the project drive, not the system one.
spool_dir = settings.storage_dir / "tmp"
spool_dir.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(spool_dir)

# shortcut: create_all never alters existing tables, move to Alembic before the first schema change
Base.metadata.create_all(engine)


@asynccontextmanager
async def lifespan(_: FastAPI):
    analysis.resume_unfinished()
    claim_pipeline.resume_unfinished()
    workflow.resume_unfinished()
    yield
    workflow.request_stop()
    claim_pipeline.shutdown()
    analysis.shutdown()
    workflow.shutdown()


app = FastAPI(title="TruthLens AI", version="0.4.0", lifespan=lifespan)


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    # Runs before the multipart parser, which would otherwise write the whole body to disk.
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "Content-Length required"}, 411)
        if int(length) > settings.max_request_mb * 1024 * 1024:
            return JSONResponse({"detail": f"Request exceeds {settings.max_request_mb} MB"}, 413)
    return await call_next(request)


app.include_router(health.router)
app.include_router(investigations.router)
app.include_router(claims.router)
app.include_router(runs.router)


@app.get("/api/models/image", tags=["models"])
def image_model():
    return detector.CARD


@app.get("/api/models/text", tags=["models"])
def text_models():
    return nlp.CARD
