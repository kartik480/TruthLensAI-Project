from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

settings.storage_dir.mkdir(parents=True, exist_ok=True)
engine = create_engine(
    settings.database_url or f"sqlite:///{(settings.storage_dir / 'truthlens.db').as_posix()}",
    connect_args={} if settings.database_url else {"timeout": 30},  # seconds that one writer waits for another
    hide_parameters=True,  # keeps claim text out of logged database errors
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db
