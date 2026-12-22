from datetime import datetime, timezone

from sqlalchemy import JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Register all application tables in one SQLAlchemy schema."""


def timestamp() -> str:
    """Return a UTC timestamp for a stored record."""
    return datetime.now(timezone.utc).isoformat()


class ChatSession(Base):
    """Associate a conversation with its owner."""
    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=timestamp)


class ChatMessage(Base):
    """Store one conversation turn and its supporting sources."""
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str]
    role: Mapped[str]
    content: Mapped[str]
    sources: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class Submission(Base):
    """Track a customer request through intake and claim registration."""
    __tablename__ = "claim_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[str]
    policy_number: Mapped[str]
    incident_date: Mapped[str]
    vehicle_type: Mapped[str]
    damage_type: Mapped[str]
    severity: Mapped[str]
    description: Mapped[str]
    claimed_amount: Mapped[float]
    evidence_present: Mapped[list] = mapped_column(JSON)
    evidence_missing: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="submitted")
    officer_note: Mapped[str | None]
    claim_id: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class Policy(Base):
    """Link policy dates and financial terms to the wording PDF."""
    __tablename__ = "policies"

    policy_number: Mapped[str] = mapped_column(primary_key=True)
    policy_type: Mapped[str]
    document_id: Mapped[str]
    effective_date: Mapped[str]
    expiry_date: Mapped[str]
    cancelled_effective_date: Mapped[str | None]
    insured_declared_value: Mapped[int]
    deductible_inr: Mapped[int]
    status: Mapped[str]

    def as_dict(self) -> dict:
        """Return the stored policy terms as plain Python values."""
        return {column.name: getattr(self, column.name) for column in Policy.__table__.columns}


class Claim(Base):
    """One row per claim. Only customer claims have a submission and owner."""
    __tablename__ = "claims"

    claim_id: Mapped[str] = mapped_column(primary_key=True)
    submission_id: Mapped[int | None] = mapped_column(unique=True)
    customer_id: Mapped[str | None]
    policy_number: Mapped[str]
    incident_date: Mapped[str]
    claim_status: Mapped[str]
    vehicle_type: Mapped[str]
    damage_type: Mapped[str]
    severity: Mapped[str | None]
    reported_description: Mapped[str]
    estimated_damage_amount: Mapped[float | None]
    claimed_amount: Mapped[float | None]
    assigned_team: Mapped[str]
    evidence_present: Mapped[list] = mapped_column(JSON)
    evidence_missing: Mapped[list] = mapped_column(JSON)

    def as_dict(self) -> dict:
        """Give the tools plain Python values without SQLAlchemy's internal fields."""
        data = {column.name: getattr(self, column.name) for column in Claim.__table__.columns}
        data["record_source"] = "registered_claims" if self.submission_id else "sample_claims"
        return data


class ReviewRequest(Base):
    """Store a preliminary assessment awaiting a human decision."""
    __tablename__ = "review_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class ReviewDecision(Base):
    """Record the reviewer's decision, rationale and resulting status."""
    __tablename__ = "review_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[int]
    decision: Mapped[str]
    reviewer_id: Mapped[str]
    reason: Mapped[str]
    previous_status: Mapped[str]
    new_status: Mapped[str]
    new_recommendation: Mapped[str | None]
    missing_items: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class ClaimEvent(Base):
    """Record a dated change or customer reply in the claim timeline."""
    __tablename__ = "claim_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int]
    review_id: Mapped[int | None] = mapped_column(unique=True)
    event: Mapped[str]
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=timestamp)
