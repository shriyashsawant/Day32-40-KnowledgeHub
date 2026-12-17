"""Small local API: health, evidence search, chat, claims assessment, review decisions.

Deterministic-tool chat orchestration + persistent assessment graph with
human-review interrupt and resume.

All request/response contracts are defined in `knowledge_hub.schemas` (Pydantic v2).
"""

import json
import re
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from langgraph.types import Command

from knowledge_hub.api.chat import answer_chat
from knowledge_hub.claims.assessment import build_assessment_graph, run_release_demo
from knowledge_hub.claims.checkpoints import get_checkpointer
from knowledge_hub.claims.claims_service import search_claim_documents
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.data.chat_history import SUMMARY_AFTER_MESSAGES, chat_context, save_summary
from knowledge_hub.retrieve.reliability import review_audit_for_claim
from knowledge_hub.schemas import (
    AssessmentRequest,
    AssessmentResponse,
    CaseAuditResponse,
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    HealthResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
)

app = FastAPI(title="KnowledgeHub Demo", version="0.1.0")
graph = build_assessment_graph(checkpointer=get_checkpointer())


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Local liveness — no Gemini, no vector database calls."""
    dataset_exists = (PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack").is_dir()
    return HealthResponse(
        status="ok",
        synthetic_dataset_available=dataset_exists,
        chroma_index_available=CHROMA_PATH.exists(),
    )


@app.post("/knowledge/search", response_model=KnowledgeSearchResponse)
def knowledge_search(request: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
    """Role-checked evidence snippets with citations."""
    try:
        results = search_claim_documents(request.query, "claims_officer", request.top_k, request.source_types)
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=503 if "index is empty" in str(error) else 400, detail=str(error)) from error
    return KnowledgeSearchResponse(ok=True, results=results, role="claims_officer")


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Run one chat turn with deterministic tools and SQLite-backed context."""
    try:
        if request.role == "customer" and not request.customer_id:
            raise HTTPException(status_code=422, detail="A selected customer ID is required for customer chat.")
        context = chat_context(request.session_id) if request.session_id else {
            "summary": "", "messages": [], "unsummarized": [],
        }
        summary = context["summary"]
        unsummarized = context["unsummarized"]
        if len(unsummarized) >= SUMMARY_AFTER_MESSAGES:
            # Retain referenced IDs locally. Recent turns still provide verbatim context.
            transcript = " ".join([summary, *(item["content"] for item in unsummarized)])
            ids = re.findall(r"\b(?:CLM|POLICY)-\d+\b", transcript.upper())
            summary = "Recent record IDs: " + ", ".join(ids[-12:]) if ids else ""
            if request.session_id:
                save_summary(request.session_id, summary, max(item["id"] for item in unsummarized))
        history = context["messages"]
        if history and history[-1]["role"] == "user" and history[-1]["content"] == request.question:
            history = history[:-1]
        result = answer_chat(
            request.question, request.role, request.customer_id, history, summary
        )
        return ChatResponse(
            answer=result["answer"],
            route=result["route"],  # type: ignore[arg-type]
            sources=result["sources"],
        )
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.post("/claims/{claim_id}/preliminary-assessment", response_model=AssessmentResponse)
def preliminary_assessment(claim_id: str, request: AssessmentRequest) -> AssessmentResponse:
    """Run the assessment graph and pause at the human-review interrupt."""
    if not claim_id.startswith("CLM-") or len(claim_id) > 32:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "claim_id has an invalid format"})
    execution_id = request.execution_id or str(uuid4())
    config = {"configurable": {"thread_id": execution_id}}
    state = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    print(json.dumps({"event": "assessment_started", "claim_id": claim_id, "execution_id": execution_id, "status": state.get("status")}))
    if not state.get("claim"):
        raise HTTPException(status_code=404, detail=state.get("error", {"error_code": "CLAIM_NOT_FOUND"}))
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
    snapshot = graph.get_state(config)
    expected_review = snapshot.values.get("review_request", {}).get("review_id")
    if expected_review != review_id or not snapshot.next:
        raise HTTPException(status_code=404, detail={"error_code": "REVIEW_NOT_FOUND", "message": "No paused workflow matches this review ID"})
    if request.decision == "override" and not request.new_recommendation:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "override requires new_recommendation"})
    if request.decision == "request_more_information" and not request.missing_items:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "request_more_information requires missing_items"})
    state = graph.invoke(Command(resume=request.model_dump(exclude={"execution_id"})), config)
    print(json.dumps({"event": "review_recorded", "review_id": review_id, "execution_id": request.execution_id, "decision": request.decision, "status": state.get("status")}))
    return ReviewDecisionResponse(
        review_id=review_id,
        execution_id=request.execution_id,
        status=state.get("status", ""),
        reviewer_decision=state.get("reviewer_decision", {}),
        audit=state.get("audit", {}),
        events=state.get("events", []),
    )


@app.get("/cases/{claim_id}/audit", response_model=CaseAuditResponse)
def case_audit(claim_id: str) -> CaseAuditResponse:
    """Review request and decision timeline for a synthetic case ID."""
    if not claim_id.startswith("CLM-") or len(claim_id) > 32:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "claim_id has an invalid format"})
    return CaseAuditResponse(**review_audit_for_claim(claim_id))
