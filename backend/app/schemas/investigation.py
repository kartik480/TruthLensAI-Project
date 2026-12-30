from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# SQLite drops the timezone; stored values are always UTC.
UtcDatetime = Annotated[
    datetime, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc))
]


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: Literal["image", "video", "audio"]
    format: str
    filename: str
    size: int
    sha256: str


class ImageAnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    findings: dict | None
    error: str | None
    created_at: UtcDatetime


class EvidenceDetailOut(EvidenceOut):
    analysis: ImageAnalysisOut | None


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    claim: str | None
    status: Literal["pending", "processing", "completed", "partial", "failed", "cancelled"] = Field(validation_alias="overall_status")
    created_at: UtcDatetime
    evidence: list[EvidenceOut]


class InvestigationDetailOut(InvestigationOut):
    evidence: list[EvidenceDetailOut]


class StatsOut(BaseModel):
    total: int
    pending: int
    processing: int
    completed: int
    partial: int
    failed: int
    cancelled: int
    images_flagged: int
    evidence_by_kind: dict[str, int]


class HealthOut(BaseModel):
    status: Literal["ok"]
    max_files: int
    max_claim_chars: int
    max_file_mb: dict[str, int]
    research_providers: dict[str, Literal["enabled", "disabled", "not_configured"]]
