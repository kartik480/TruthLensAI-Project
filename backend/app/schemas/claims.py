from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.config import settings
from app.schemas.investigation import UtcDatetime

Category = Literal["verifiable", "opinion", "prediction", "unclear"]
Outcome = Literal["supported", "contradicted", "mixed", "inconclusive", "not_verifiable"]
Relation = Literal["supports", "contradicts", "context", "unrelated"]


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Enter the text to check")
    if any("\ud800" <= c <= "\udfff" for c in value):  # half a character; it cannot be stored
        raise ValueError("The text contains damaged characters")
    return value.strip()


class ClaimTextIn(BaseModel):
    text: Annotated[str, Field(max_length=settings.max_claim_chars), AfterValidator(_not_blank)]


class ResearchIn(BaseModel):
    claim_ids: list[str] | None = Field(None, description="Verifiable claims to research; all of them when omitted")


class EntityOut(BaseModel):
    text: str
    label: str
    group: str


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    outcome: Outcome
    explanation: str
    rule: str
    evidence_ids: list[str]
    research_complete: bool
    provider_status: dict[str, str]
    indicators: dict
    limitations: list[str]
    unresolved_questions: list[str]
    # No calibration data exists for claim outcomes, so no confidence number is given.
    confidence: None = None
    uncertainty: str = (
        "Not calibrated. The outcome follows fixed rules over the cited evidence; evidence strength counts independent "
        "sources and is not a probability. Per-passage stance scores are the model's output for that passage, "
        "not the probability that the claim is true."
    )
    created_at: UtcDatetime


class ClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    position: int
    text: str
    start: int
    end: int
    category: Category
    specific: bool
    reasons: list[str]
    entities: list[EntityOut]
    selected: bool
    assessment: AssessmentOut | None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    url: str
    domain: str
    title: str
    publisher: str
    published_at: str | None
    date_kind: str | None
    source_type: str
    provider: str
    quality: dict
    retrieved_at: UtcDatetime


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    position: int
    excerpt: str
    relation: Relation
    relevance: float
    scores: dict[str, float] | None
    independence_group: str
    query: str
    rating: str | None
    source: SourceOut


class ClaimRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    investigation_id: str
    status: Literal["extracted", "researching", "completed", "failed"]
    error: str | None
    config: dict
    created_at: UtcDatetime
    finished_at: UtcDatetime | None
    original_text: str
    claims: list[ClaimOut]


class ClaimRunSummaryOut(BaseModel):
    id: str
    investigation_id: str
    status: str
    created_at: UtcDatetime
    finished_at: UtcDatetime | None
    original_text: str
    claims: int
    verifiable: int
    outcomes: dict[str, int]  # completed research only
    incomplete: int


class ClaimEvidenceOut(BaseModel):
    claim_id: str
    text: str
    category: Category
    supporting: list[EvidenceOut]
    contradicting: list[EvidenceOut]
    contextual: list[EvidenceOut]
    unrelated: list[EvidenceOut]


class RunEvidenceOut(BaseModel):
    run_id: str
    status: str
    claims: list[ClaimEvidenceOut]


class ClaimReportOut(ClaimEvidenceOut):
    """Standard claim output, the text-modality input for Cross-modal Evidence Fusion (milestone 4)."""

    schema_version: Literal["claim-report/1"] = "claim-report/1"
    modality: Literal["text"] = "text"
    run_id: str
    investigation_id: str
    original_text: str
    span: tuple[int, int]
    entities: list[EntityOut]
    specific: bool
    source_references: list[SourceOut]
    assessment: AssessmentOut | None
    confidence: None = None
    unresolved_questions: list[str]


class RunAssessmentOut(BaseModel):
    run_id: str
    investigation_id: str
    status: str
    research_complete: bool
    claims: list[ClaimReportOut]
