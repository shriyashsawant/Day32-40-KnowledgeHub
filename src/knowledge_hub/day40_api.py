"""Small local API for health, evidence search, and resumable review flow."""

# Import JSON for short structured logs with a correlation ID.
import json
# Import UUID generation for each assessment execution.
from uuid import uuid4
# Import FastAPI response errors and typed request fields.
from fastapi import FastAPI, HTTPException
# Import Pydantic request validation.
from pydantic import BaseModel, Field
# Import a local checkpointer for pause/resume during this server process.
from langgraph.checkpoint.memory import MemorySaver
# Import resume commands for the human-review decision route.
from langgraph.types import Command
# Reuse the evidence-search function and workflow graph.
from knowledge_hub.day38_mcp_tools import search_knowledge
from knowledge_hub.day40_release import build_assessment_graph
# Read local paths and safe liveness metadata.
from knowledge_hub.settings import CHROMA_PATH, PROJECT_ROOT
# Reuse the audit query for a case.
from knowledge_hub.day39_reliability import review_audit_for_claim

# Create the local API with a single in-memory workflow checkpointer.
app = FastAPI(title="KnowledgeHub Demo", version="0.1.0")
# Keep a workflow checkpoint alive between the assessment and review requests.
graph = build_assessment_graph(checkpointer=MemorySaver())


# Validate search input and keep returned result counts bounded.
class KnowledgeSearchRequest(BaseModel):
    # Accept a short search question from an internal demo caller.
    query: str = Field(min_length=1, max_length=500)
    # Limit the result count to the MCP tool's same small range.
    top_k: int = Field(default=5, ge=1, le=5)
    # Restrict any requested document category to the known synthetic types.
    source_types: list[str] | None = None


# Allow a caller to reuse one thread ID for pause and resume.
class AssessmentRequest(BaseModel):
    # Generate a server-side execution ID when the caller omits this field.
    execution_id: str | None = Field(default=None, min_length=1, max_length=80)


# Validate a reviewer decision separately from the original AI recommendation.
class ReviewDecisionRequest(BaseModel):
    # Identify the same graph thread that returned the review interrupt.
    execution_id: str = Field(min_length=1, max_length=80)
    # Require a named reviewer in this synthetic local example.
    reviewer_id: str = Field(min_length=1, max_length=80)
    # Restrict decisions to the documented human choices.
    decision: str = Field(pattern="^(approve|override|request_more_information)$")
    # Keep a meaningful reason in every audit entry.
    reason: str = Field(min_length=10, max_length=1000)
    # Require an explicit revised recommendation for an override.
    new_recommendation: str | None = Field(default=None, max_length=500)
    # Record specific missing items when more information is requested.
    missing_items: list[str] = Field(default_factory=list, max_length=20)


# Report local liveness without calling Gemini or the vector database.
@app.get("/health")
def health() -> dict[str, str | bool]:
    # Check whether the included fictional dataset remains present.
    dataset_exists = (PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack").is_dir()
    # Return process and index indicators without exposing settings or secrets.
    return {"status": "ok", "synthetic_dataset_available": dataset_exists, "chroma_index_available": CHROMA_PATH.exists()}


# Return short role-checked evidence snippets with citations.
@app.post("/knowledge/search")
def knowledge_search(request: KnowledgeSearchRequest) -> dict:
    # Use the local claims-officer role for this un-authenticated lesson API.
    result = search_knowledge(request.query, request.source_types, request.top_k, role="claims_officer")
    # Convert controlled tool permission errors to a safe HTTP error.
    if not result.get("ok"):
        raise HTTPException(status_code=403 if result.get("error_code") == "PERMISSION_DENIED" else 400, detail=result)
    # Return evidence and citations without an ungrounded generated answer.
    return result


# Run an assessment and stop at its explicit human-review interrupt.
@app.post("/claims/{claim_id}/preliminary-assessment")
def preliminary_assessment(claim_id: str, request: AssessmentRequest) -> dict:
    # Bound claim identifiers before looking them up.
    if not claim_id.startswith("CLM-") or len(claim_id) > 32:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "claim_id has an invalid format"})
    # Reuse the caller's correlation ID or create a new one.
    execution_id = request.execution_id or str(uuid4())
    config = {"configurable": {"thread_id": execution_id}}
    # Invoke the local graph until it completes or pauses for a reviewer.
    state = graph.invoke({"claim_id": claim_id, "execution_id": execution_id}, config)
    # Log a short JSON event with the trace ID and current state.
    print(json.dumps({"event": "assessment_started", "claim_id": claim_id, "execution_id": execution_id, "status": state.get("status")}))
    # Return a safe controlled result for an unknown claim.
    if not state.get("claim"):
        raise HTTPException(status_code=404, detail=state.get("error", {"error_code": "CLAIM_NOT_FOUND"}))
    # Return the interrupt packet, report, and events to the local reviewer UI.
    return {"claim_id": claim_id, "execution_id": execution_id, "status": state.get("status"), "paused_for_review": bool(state.get("__interrupt__")), "report": state.get("report"), "review_request": state.get("review_request"), "events": state.get("events", [])}


# Resume the same saved graph thread with one validated reviewer choice.
@app.post("/reviews/{review_id}/decision")
def submit_review_decision(review_id: int, request: ReviewDecisionRequest) -> dict:
    # Use the execution ID returned by the assessment route as the checkpoint key.
    config = {"configurable": {"thread_id": request.execution_id}}
    # Verify that this thread is waiting on the review ID in the request path.
    snapshot = graph.get_state(config)
    expected_review = snapshot.values.get("review_request", {}).get("review_id")
    if expected_review != review_id or not snapshot.next:
        raise HTTPException(status_code=404, detail={"error_code": "REVIEW_NOT_FOUND", "message": "No paused workflow matches this review ID"})
    # Require the extra typed field for whichever branch needs it.
    if request.decision == "override" and not request.new_recommendation:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "override requires new_recommendation"})
    if request.decision == "request_more_information" and not request.missing_items:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "request_more_information requires missing_items"})
    # Resume the exact checkpoint with the separately supplied reviewer choice.
    state = graph.invoke(Command(resume=request.model_dump(exclude={"execution_id"})), config)
    # Log only state labels and IDs, never full report text or hidden reasoning.
    print(json.dumps({"event": "review_recorded", "review_id": review_id, "execution_id": request.execution_id, "decision": request.decision, "status": state.get("status")}))
    # Return the final status and audit trail for the caller.
    return {"review_id": review_id, "execution_id": request.execution_id, "status": state.get("status"), "reviewer_decision": state.get("reviewer_decision"), "audit": state.get("audit"), "events": state.get("events", [])}


# Return the review request and decision timeline for a synthetic case ID.
@app.get("/cases/{claim_id}/audit")
def case_audit(claim_id: str) -> dict:
    # Reject malformed IDs before querying the small local ledger.
    if not claim_id.startswith("CLM-") or len(claim_id) > 32:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_ARGUMENT", "message": "claim_id has an invalid format"})
    # Return only this claim's recorded review history.
    return review_audit_for_claim(claim_id)
