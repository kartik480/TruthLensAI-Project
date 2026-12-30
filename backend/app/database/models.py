from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, case, select
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    claim: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
    evidence: Mapped[list["Evidence"]] = relationship(lazy="selectin")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    format: Mapped[str] = mapped_column(String(8))
    filename: Mapped[str] = mapped_column(String(255))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    analysis: Mapped["ImageAnalysis | None"] = relationship()


def _now():
    return datetime.now(timezone.utc)


class ClaimRun(Base):
    """One extraction of an investigation's claim text, and the research that follows it.

    status: extracted (waiting for research) > researching > completed / failed.
    """

    __tablename__ = "claim_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="extracted", index=True)
    error: Mapped[str | None] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    investigation: Mapped[Investigation] = relationship(lazy="joined")
    claims: Mapped[list["Claim"]] = relationship(lazy="selectin", order_by="Claim.position")
    sources: Mapped[list["ClaimSource"]] = relationship(lazy="selectin")

    @property
    def original_text(self) -> str:
        return self.investigation.claim or ""


class Claim(Base):
    """A statement extracted verbatim from the investigation text, with its classification."""

    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    run_id: Mapped[str] = mapped_column(ForeignKey("claim_runs.id"), index=True)
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    start: Mapped[int]
    end: Mapped[int]
    category: Mapped[str] = mapped_column(String(16))
    specific: Mapped[bool]
    reasons: Mapped[list] = mapped_column(JSON)
    entities: Mapped[list] = mapped_column(JSON)
    selected: Mapped[bool] = mapped_column(default=False)
    evidence: Mapped[list["ClaimEvidence"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="ClaimEvidence.position"
    )
    assessment: Mapped["ClaimAssessment | None"] = relationship(lazy="selectin", cascade="all, delete-orphan")


class ClaimSource(Base):
    """A document returned by a research provider. One row per URL per run."""

    __tablename__ = "claim_sources"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    run_id: Mapped[str] = mapped_column(ForeignKey("claim_runs.id"), index=True)
    url: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str] = mapped_column(String(255))
    published_at: Mapped[str | None] = mapped_column(String(40))
    date_kind: Mapped[str | None] = mapped_column(String(16))
    source_type: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(16))
    quality: Mapped[dict] = mapped_column(JSON)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ClaimEvidence(Base):
    """A passage from a source and its relationship to one claim."""

    __tablename__ = "claim_evidence"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("claim_sources.id"), index=True)
    position: Mapped[int]  # cited as E{position} in the assessment
    excerpt: Mapped[str] = mapped_column(Text)
    # supports / contradicts / context / unrelated
    relation: Mapped[str] = mapped_column(String(16))
    relevance: Mapped[float]
    scores: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    independence_group: Mapped[str] = mapped_column(String(255))
    query: Mapped[str] = mapped_column(Text)
    rating: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[ClaimSource] = relationship(lazy="selectin")


class ClaimAssessment(Base):
    """Rule-based outcome for one claim. Written only from stored evidence."""

    __tablename__ = "claim_assessments"

    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), primary_key=True)
    outcome: Mapped[str] = mapped_column(String(16))
    explanation: Mapped[str] = mapped_column(Text)
    rule: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list] = mapped_column(JSON)
    research_complete: Mapped[bool]
    provider_status: Mapped[dict] = mapped_column(JSON)
    indicators: Mapped[dict] = mapped_column(JSON)
    limitations: Mapped[list] = mapped_column(JSON)
    unresolved_questions: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ImageAnalysis(Base):
    """Exactly one of findings and error is set."""

    __tablename__ = "image_analyses"

    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"), primary_key=True)
    findings: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class InvestigationRun(Base):
    """One pass of the agent workflow. trace is updated after every step; report is written at the end."""

    __tablename__ = "investigation_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)  # running / completed / partial / failed / cancelled
    trace: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Investigation.status covers only the first processing of its files or claim. What people see follows the newest agent run.
_newest_run = (
    select(InvestigationRun.status)
    .where(InvestigationRun.investigation_id == Investigation.id)
    .order_by(InvestigationRun.created_at.desc())
    .limit(1)
    .correlate_except(InvestigationRun)
    .scalar_subquery()
)
Investigation.overall_status = column_property(
    case((_newest_run.is_(None), Investigation.status), (_newest_run == "running", "processing"), else_=_newest_run)
)
