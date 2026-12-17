"""Pydantic schemas — single source of truth for all request/response contracts.

Every schema below is a Pydantic v2 model. They are used by:
- FastAPI endpoints (request validation + response_model serialization)
- Internal layer boundaries (typed data contracts between ingest/retrieve/claims/api)
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Domain schemas (synthetic dataset entities)
# ---------------------------------------------------------------------------

class ClaimBase(BaseModel):
    claim_id: str = Field(pattern=r"^CLM-\d{4}$")
    policy_number: str = Field(pattern=r"^POLICY-\d{4}$")
    vehicle_type: str
    damage_type: str
    severity: str
    incident_date: str
    reported_description: str
    claim_status: str
    evidence_present: list[str] = Field(default_factory=list)
    evidence_missing: list[str] = Field(default_factory=list)
    record_source: Literal["claims.json", "registered_claims.sqlite"] = "claims.json"


class Claim(ClaimBase):
    """Full claim record returned by claim lookup tools."""


class PolicyBase(BaseModel):
    policy_number: str = Field(pattern=r"^POLICY-\d{4}$")
    policy_type: str
    effective_date: str
    expiry_date: str
    cancelled_effective_date: str | None = None


class Policy(PolicyBase):
    """Full policy record returned by policy lookup tools."""


class CoverageResult(BaseModel):
    rule_id: str
    coverage_result: Literal["covered", "not_covered", "needs_review"]
    reason: str


class Estimate(BaseModel):
    rate_card_id: str
    currency: str = "INR"
    line_items: list[dict[str, Any]]
    labour: float
    tax: float
    total: float
    assumptions: list[str]


class DocumentChunk(BaseModel):
    """One retrieved passage from Chroma with provenance metadata."""
    document_id: str
    source_type: Literal["policy", "sop", "historical_claim", "customer_policy"]
    section: str | int
    text: str
    access_level: str | None = None
    page_number: int | None = None


# ---------------------------------------------------------------------------
# Tool result schemas
# ---------------------------------------------------------------------------

class ClaimLookupResult(BaseModel):
    ok: bool
    message: str | None = None
    claims: list[Claim] = Field(default_factory=list)


class PolicyLookupResult(BaseModel):
    ok: bool
    message: str | None = None
    policy: Policy | None = None


class CoverageCheckResult(BaseModel):
    ok: bool
    message: str | None = None
    claim: Claim | None = None
    coverage: CoverageResult | None = None


class RateCardEstimateResult(BaseModel):
    ok: bool
    message: str | None = None
    claim: Claim | None = None
    estimate: Estimate | None = None


class DocumentRetrievalResult(BaseModel):
    ok: bool
    message: str | None = None
    results: list[DocumentChunk] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request schemas
# ---------------------------------------------------------------------------

class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5)
    source_types: list[str] | None = None


class ChatRequest(BaseModel):
    """One chat turn forwarded from the browser UI."""

    question: str = Field(min_length=1, max_length=2000)
    role: str = Field(default="claims_officer", pattern="^(customer|claims_officer|claims_reviewer)$")
    customer_id: str | None = Field(default=None, pattern="^customer-[0-9]{4}$")
    session_id: str | None = Field(default=None, min_length=1, max_length=100)


class AssessmentRequest(BaseModel):
    execution_id: str | None = Field(default=None, min_length=1, max_length=80)


class ReviewDecisionRequest(BaseModel):
    execution_id: str = Field(min_length=1, max_length=80)
    reviewer_id: str = Field(min_length=1, max_length=80)
    decision: str = Field(pattern="^(approve|override|request_more_information)$")
    reason: str = Field(min_length=10, max_length=1000)
    new_recommendation: str | None = Field(default=None, max_length=500)
    missing_items: list[str] = Field(default_factory=list, max_length=20)


# ---------------------------------------------------------------------------
# API response schemas
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status: str
    synthetic_dataset_available: bool
    chroma_index_available: bool


class KnowledgeSearchResponse(BaseModel):
    ok: bool
    results: list[dict[str, Any]]
    role: str


class ChatResponse(BaseModel):
    answer: str
    route: Literal["tool_agent", "greeting", "local"]
    sources: list[dict[str, str]]


class AssessmentResponse(BaseModel):
    claim_id: str
    execution_id: str
    status: str
    paused_for_review: bool
    report: dict[str, Any] | None = None
    review_request: dict[str, Any] | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)


class ReviewDecisionResponse(BaseModel):
    review_id: int
    execution_id: str
    status: str
    reviewer_decision: dict[str, Any]
    audit: dict[str, Any]
    events: list[dict[str, Any]] = Field(default_factory=list)


class CaseAuditResponse(BaseModel):
    ok: bool
    claim_id: str
    reviews: list[dict[str, Any]]


class ErrorResponse(BaseModel):
    error_code: str
    message: str
