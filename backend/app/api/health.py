from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.schemas.investigation import HealthOut
from app.services.claims.research import provider_config

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return HealthOut(
        status="ok",
        max_files=settings.max_files,
        max_claim_chars=settings.max_claim_chars,
        max_file_mb=settings.max_file_mb,
        research_providers=provider_config(),
    )
