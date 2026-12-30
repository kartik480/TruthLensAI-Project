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
    max_video_megapixels: int = 36  # per frame; 8K is 33
    # Requests. The defaults fit local use: the page on port 5173 and the API docs on port 8010.
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8010", "http://127.0.0.1:8010"]
    max_posts_per_minute: int = 60
    max_queued: int = 20  # investigations, media analyses and claim research, each
    min_free_disk_mb: int = 2048
    # Claim research. Keys are optional; a provider without one is reported as not configured.
    research_providers: list[str] = ["wikipedia", "web", "fact_check"]
    tavily_api_key: SecretStr | None = None
    google_factcheck_api_key: SecretStr | None = None
    research_timeout_s: float = 15
    max_claims_per_run: int = 20
    max_research_claims: int = 10
    results_per_query: int = 5


settings = Settings()
