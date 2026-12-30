from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.investigation import UtcDatetime

RunStatus = Literal["running", "completed", "partial", "failed", "cancelled"]


class StepOut(BaseModel):
    key: str
    agent: str
    status: Literal["running", "completed", "partial", "failed", "skipped"]
    summary: str
    attempt: int = 1
    seconds: float = 0
    source_urls: list[str] = []


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    status: RunStatus
    trace: list[StepOut]
    report: dict | None
    created_at: UtcDatetime
    finished_at: UtcDatetime | None


class RunSummaryOut(BaseModel):
    id: str
    investigation_id: str
    status: RunStatus
    title: str
    assessment: str | None
    created_at: UtcDatetime
    finished_at: UtcDatetime | None
    unfinished: list[str]  # agents whose step ended partial or failed
    # From the saved report; None when the run has none.
    claims: int | None
    passages: int | None
    sources: int | None


class CheckOut(BaseModel):
    status: str
    reason: str


class ImageClaimOut(BaseModel):
    claim: str
    similarity: float
    relation: Literal["related", "unrelated", "unclear"]
    subject_mismatch: Literal["no", "possible", "unclear"]
    date: CheckOut
    place: CheckOut = CheckOut(status="not_checkable", reason="Places are compared with the file's GPS data in a full investigation.")
    device: str
    seconds: float
    limitations: list[str]
