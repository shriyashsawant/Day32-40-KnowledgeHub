"""Create the FastAPI application and register each group of endpoints."""

from fastapi import FastAPI

from knowledge_hub.api import assistant, auth, cases
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.schemas import HealthResponse

app = FastAPI(title="KnowledgeHub Demo", version="0.1.0")
app.include_router(auth.router)
app.include_router(assistant.router)
app.include_router(cases.router)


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
