"""HTTP endpoints for the fictional claims demo."""

from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Path
from langgraph.types import Command

from knowledge_hub.chat.chat import chat_turn
from knowledge_hub.claims.assessment import build_assessment_graph
from knowledge_hub.claims.checkpoints import get_checkpointer
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.data.reviews import (
    ReviewAlreadyDecided,
    review_audit_for_claim,
    validate_decision,
)
from knowledge_hub.retrieve.search import search_claim_documents
from knowledge_hub.schemas import (
    AssessmentRequest,
    AssessmentResponse,
    CaseAuditResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
)

ClaimId = Annotated[str, Path(pattern=r"^CLM-\d+$", max_length=32)]

app = FastAPI(title="KnowledgeHub Demo", version="0.1.0")
graph = build_assessment_graph(checkpointer=get_checkpointer())


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Check that the API is running and the local data folders exist."""
    # Health checks never call Gemini.
    dataset_exists = (PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack").is_dir()
    return HealthResponse(
        status="ok",
        synthetic_dataset_available=dataset_exists,
        chroma_index_available=CHROMA_PATH.exists(),
    )


@app.post("/knowledge/search", response_model=KnowledgeSearchResponse)
def knowledge_search(request: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
    """Search the officer-visible PDFs and return matching passages and pages."""
    # This endpoint exposes only policy and procedure documents.
    try:
        results = search_claim_documents(
            request.query, "claims_officer", request.top_k, request.source_types
        )
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except (ValueError, RuntimeError) as error:
        raise HTTPException(
            status_code=503 if "index is empty" in str(error) else 400, detail=str(error)
        ) from error
    return KnowledgeSearchResponse(ok=True, results=results, role="claims_officer")


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Load the session, ask Gemini and return the saved answer with its sources."""
    # Chat owns the SQL history and the model loop. The API validates the reply.
    try:
        return ChatResponse(**chat_turn(**request.model_dump()))
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.post("/claims/{claim_id}/preliminary-assessment", response_model=AssessmentResponse)
def preliminary_assessment(claim_id: ClaimId, request: AssessmentRequest) -> AssessmentResponse:
    """Run the assessment graph and pause at the human-review interrupt."""
    # A unique thread lets the reviewer continue the same assessment later.
    execution_id = request.execution_id or str(uuid4())
    config = {"configurable": {"thread_id": execution_id}}
    if graph.get_state(config).values:
        raise HTTPException(status_code=409, detail="Execution ID already in use.")
    state = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    if not state.get("claim"):
        raise HTTPException(
            status_code=404, detail=state.get("error", {"error_code": "CLAIM_NOT_FOUND"})
        )
    return AssessmentResponse(
        claim_id=claim_id,
        execution_id=execution_id,
        status=state.get("status", ""),
        paused_for_review=bool(state.get("__interrupt__")),
        report=state.get("report"),
        review_request=state.get("review_request"),
        events=state.get("events", []),
    )


@app.post("/reviews/{review_id}/decision", response_model=ReviewDecisionResponse)
def submit_review_decision(review_id: int, request: ReviewDecisionRequest) -> ReviewDecisionResponse:
    """Resume the same saved graph thread with one validated reviewer choice."""
    config = {"configurable": {"thread_id": request.execution_id}}
    # Check the review ID before resuming a saved workflow.
    snapshot = graph.get_state(config)
    expected_review = snapshot.values.get("review_request", {}).get("review_id")
    if expected_review != review_id or not snapshot.next:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "REVIEW_NOT_FOUND",
                "message": "No paused workflow matches this review ID",
            },
        )
    decision = request.model_dump(exclude={"execution_id"})
    try:
        validate_decision(**decision)
        state = graph.invoke(Command(resume=decision), config)
    except ReviewAlreadyDecided as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return ReviewDecisionResponse(
        review_id=review_id,
        execution_id=request.execution_id,
        status=state.get("status", ""),
        reviewer_decision=state.get("reviewer_decision", {}),
        audit=state.get("audit", {}),
        events=state.get("events", []),
    )


@app.get("/cases/{claim_id}/audit", response_model=CaseAuditResponse)
def case_audit(claim_id: ClaimId) -> CaseAuditResponse:
    """Review request and decision timeline for a synthetic case ID."""
    # Reading the audit does not restart the assessment.
    return CaseAuditResponse(**review_audit_for_claim(claim_id))
