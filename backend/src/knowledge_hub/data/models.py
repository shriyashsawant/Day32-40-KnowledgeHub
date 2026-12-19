"""Application tables. LangGraph manages its own checkpoint tables."""

from datetime import datetime, timezone

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from knowledge_hub.data.database import Base, engine


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=timestamp)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str]
    role: Mapped[str]
    content: Mapped[str]
    sources: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class Submission(Base):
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


class ReviewRequest(Base):
    __tablename__ = "review_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(default=timestamp)


class ReviewDecision(Base):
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
    __tablename__ = "claim_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int]
    review_id: Mapped[int | None] = mapped_column(unique=True)
    event: Mapped[str]
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=timestamp)


# Create missing tables on a fresh installation. Existing data is preserved.
Base.metadata.create_all(engine)
