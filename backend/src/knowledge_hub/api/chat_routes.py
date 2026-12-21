"""Chat and knowledge search endpoints."""

from fastapi import APIRouter, Depends, HTTPException

from knowledge_hub.api.auth import current_user
from knowledge_hub.chat.chat_agent import chat_turn
from knowledge_hub.retrieve.claim_document_search import search_claim_documents
from knowledge_hub.api_schemas import (
    ChatRequest,
    ChatResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)

router = APIRouter()


@router.post("/knowledge/search")
def knowledge_search(
    request: KnowledgeSearchRequest,
    user: dict = Depends(current_user),
) -> KnowledgeSearchResponse:
    """Search the PDFs available to the signed-in role and return cited passages."""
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


@router.post("/chat")
def chat(request: ChatRequest, user: dict = Depends(current_user)) -> ChatResponse:
    """Load the session, ask Gemini and return the saved answer with its sources."""
    # Chat owns the SQL history and the model loop. The API validates the reply.
    if request.role != user["role"]:
        raise HTTPException(status_code=403, detail="Chat role must match the signed-in account.")
    try:
        result = chat_turn(
            question=request.question,
            role=user["role"],
            customer_id=request.customer_id,
            session_id=request.session_id,
            retry_from=request.retry_from,
        )
        return ChatResponse.model_validate(result)
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
