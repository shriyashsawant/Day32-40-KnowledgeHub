"""Create the FastAPI application and register each group of endpoints."""

from fastapi import FastAPI

from knowledge_hub.api import chat_routes, auth, claim_routes
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.api_schemas import HealthResponse

app = FastAPI(title="KnowledgeHub Demo", version="0.1.0")
# Each router groups related endpoints. FastAPI uses their return types to validate replies.
app.include_router(auth.router)       # Sign in and check the current user
app.include_router(chat_routes.router)  # Chat and document search
app.include_router(claim_routes.router)      # Assessment, review and audit history


@app.get("/health")
def health() -> HealthResponse:
    """Check that the API is running and the local data folders exist."""
    # Health checks never call Gemini.
    dataset_exists = (PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack").is_dir()
    return HealthResponse(
        status="ok",
        synthetic_dataset_available=dataset_exists,
        chroma_index_available=CHROMA_PATH.exists(),
    )
