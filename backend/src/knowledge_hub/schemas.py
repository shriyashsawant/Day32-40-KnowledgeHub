from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class KnowledgeSearchRequest(BaseModel):
    """Request ranked document passages for the signed-in role."""
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5)
    source_types: list[str] | None = None


class LoginRequest(BaseModel):
    """Supply the credentials for a demo account."""
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(BaseModel):
    """Return the signed token and identity for a successful login."""
    access_token: str
    token_type: str = "bearer"
    username: str
    role: Literal["customer", "claims_officer", "claims_reviewer"]


class ClaimSubmissionRequest(BaseModel):
    """Submit a new claim or correct a returned request."""
    customer_id: str = Field(pattern="^customer-[0-9]{4}$")
    policy_number: str = Field(min_length=1, max_length=40)
    incident_date: str = Field(min_length=1, max_length=10)
    vehicle_type: str = Field(min_length=1, max_length=40)
    damage_type: str = Field(min_length=1, max_length=80)
    severity: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=1, max_length=1000)
    claimed_amount: float = Field(ge=0)
    evidence_present: list[str] = Field(default_factory=list, max_length=30)
    submission_id: int | None = Field(default=None, gt=0)


class OfficerIntakeRequest(BaseModel):
    """Record an officer's note when registering or returning a submission."""
    officer_note: str = Field(min_length=1, max_length=1000)


class CustomerResponseRequest(BaseModel):
    """Link the customer's reply to a specific review."""
    customer_id: str = Field(pattern="^customer-[0-9]{4}$")
    review_id: int = Field(gt=0)
    reply: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    """One chat turn forwarded from the browser UI."""

    retry_from: int | None = Field(default=None, ge=0)
    question: str = Field(min_length=1, max_length=2000)
    role: str = Field(default="claims_officer", pattern="^(customer|claims_officer|claims_reviewer)$")
    customer_id: str | None = Field(default=None, pattern="^customer-[0-9]{4}$")
    session_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=100)


class AssessmentRequest(BaseModel):
    """Start an assessment, reopen a pending review or confirm reassessment."""
    retry_policy_advisory: bool = False
    previous_review_id: int | None = Field(default=None, gt=0)
    pending_review_id: int | None = Field(default=None, gt=0)
    execution_id: str | None = Field(default=None, min_length=1, max_length=80)


class ReviewDecisionRequest(BaseModel):
    """Resume a paused assessment with the reviewer's decision and reason."""
    execution_id: str = Field(min_length=1, max_length=80)
    decision: str = Field(pattern="^(approve|override|request_more_information)$")
    reason: str = Field(min_length=10, max_length=1000)
    new_recommendation: str | None = Field(default=None, max_length=500)
    missing_items: list[str] = Field(default_factory=list, max_length=20)


class HealthResponse(BaseModel):
    """Report API readiness and the availability of the dataset and index."""
    status: str
    synthetic_dataset_available: bool
    chroma_index_available: bool


class KnowledgeSearchResponse(BaseModel):
    """Return the passages visible to the requesting role."""
    ok: bool
    results: list[dict[str, Any]]
    role: str


class ChatResponse(BaseModel):
    """Return the assistant's answer, sources and conversation ID."""
    answer: str
    route: Literal["tool_agent"]
    session_id: str
    sources: list[dict[str, str]]


class AssessmentResponse(BaseModel):
    """Report assessment progress and any pending review."""
    claim_id: str
    execution_id: str
    status: str
    paused_for_review: bool
    report: dict[str, Any] | None = None
    review_request: dict[str, Any] | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)


class ReviewDecisionResponse(BaseModel):
    """Return the recorded decision, resulting status and audit history."""
    review_id: int
    execution_id: str
    status: str
    reviewer_decision: dict[str, Any]
    audit: dict[str, Any]
    events: list[dict[str, Any]] = Field(default_factory=list)


class CaseAuditResponse(BaseModel):
    """List reviews and decisions for one claim."""
    ok: bool
    claim_id: str
    reviews: list[dict[str, Any]]
