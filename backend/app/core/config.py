import os
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]

# Weights that transformers loads on helper threads keep their RAM after moving to the GPU (Windows, transformers 5).
os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")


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
    # Claim research. Keys are optional; a provider without one is reported as not configured.
    research_providers: list[str] = ["wikipedia", "web", "fact_check"]
    tavily_api_key: SecretStr | None = None
    google_factcheck_api_key: SecretStr | None = None
    research_timeout_s: float = 15
    max_claims_per_run: int = 20
    max_research_claims: int = 10
    results_per_query: int = 5


settings = Settings()
