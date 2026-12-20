"""Chat and knowledge search endpoints."""

from fastapi import APIRouter, Depends, HTTPException

from knowledge_hub.api.auth import current_user, require_roles
from knowledge_hub.chat.chat_agent import chat_turn
from knowledge_hub.retrieve.claims_rag import search_claim_documents
from knowledge_hub.schemas import (
    ChatRequest,
    ChatResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)

router = APIRouter()


@router.post("/knowledge/search", response_model=KnowledgeSearchResponse)
def knowledge_search(
    request: KnowledgeSearchRequest,
    user: dict = Depends(require_roles("customer", "claims_officer", "claims_reviewer")),
) -> KnowledgeSearchResponse:
    """Search the officer-visible PDFs and return matching passages and pages."""
    # This endpoint exposes only policy and procedure documents.
    try:
        results = search_claim_documents(
            request.query, user["role"], request.top_k, request.source_types
        )
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except (ValueError, RuntimeError) as error:
        raise HTTPException(
            status_code=503 if "index is empty" in str(error) else 400, detail=str(error)
        ) from error
    return KnowledgeSearchResponse(ok=True, results=results, role=user["role"])


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, user: dict = Depends(current_user)) -> ChatResponse:
    """Load the session, ask Gemini and return the saved answer with its sources."""
    # Chat owns the SQL history and the model loop. The API validates the reply.
    if request.role != user["role"]:
        raise HTTPException(status_code=403, detail="Chat role must match the signed-in account.")
    try:
        return ChatResponse(**chat_turn(**request.model_dump()))
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
