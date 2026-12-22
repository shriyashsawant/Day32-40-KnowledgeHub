"""Create the FastAPI application and register each group of endpoints."""

from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI

from knowledge_hub.api import assistant, auth, cases, intake, reads
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.data.claims_data import initialize_data
from knowledge_hub.data.database import initialize_database
from knowledge_hub.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # The API process owns schema creation and seed-data writes.
    initialize_database()
    initialize_data()
    yield


app = FastAPI(title="KnowledgeHub Demo", version="0.1.0", lifespan=lifespan)
logger = logging.getLogger(__name__)
# Each router groups related endpoints. FastAPI uses their return types to validate replies.
app.include_router(auth.router)       # Sign in and check the current user
app.include_router(assistant.router)  # Chat and document search
app.include_router(cases.router)      # Assessment, review and audit history
app.include_router(intake.router)     # Customer submissions and officer intake writes
app.include_router(reads.router)       # SQLite-backed workspace reads


@app.middleware("http")
async def log_request(request, call_next):
    """Log request ID, route, outcome and elapsed time without request contents."""
    request_id = uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("api_request_failed request_id=%s method=%s", request_id, request.method)
        raise
    route = request.scope.get("route")
    route_path = getattr(route, "path", "unmatched")
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "api_request request_id=%s method=%s route=%s status=%s elapsed_ms=%.1f",
        request_id, request.method, route_path, response.status_code, elapsed_ms,
    )
    return response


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
