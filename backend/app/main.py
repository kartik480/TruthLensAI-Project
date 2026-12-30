import tempfile
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.agents import workflow
from app.api import claims, health, investigations, runs
from app.core import security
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

app.middleware("http")(security.guard)
# Refusing other host names stops a hostile page from pointing its own domain at this computer (DNS rebinding).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)
app.add_exception_handler(RequestValidationError, security.invalid_input)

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
