from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRUTHLENS_", env_file=ROOT / "backend/.env")

    storage_dir: Path = ROOT / "storage"
    models_dir: Path = ROOT / "storage" / "models"
    # Empty means SQLite inside storage_dir; set a PostgreSQL URL once pgvector is needed.
    database_url: str = ""
    max_files: int = 5
    max_image_megapixels: int = 50
    max_claim_chars: int = 20_000
    max_request_mb: int = 300
    max_file_mb: dict[str, int] = {"image": 20, "audio": 50, "video": 200}


settings = Settings()
