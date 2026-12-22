from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi_offline import FastAPIOffline

from knowledge_hub.api import assistant, auth, cases, intake, reads
from knowledge_hub.config.settings import CHROMA_PATH, PROJECT_ROOT
from knowledge_hub.data.claims_data import initialize_data
from knowledge_hub.data.database import initialize_database
from knowledge_hub.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create the database schema and seed missing records before serving requests."""
    initialize_database()
    initialize_data()
    yield


app = FastAPIOffline(
    title="KnowledgeHub Demo",
    version="0.1.0",
    lifespan=lifespan,
    description="Use POST /auth/login to sign in. Paste the access_token value into Authorize.",
    swagger_ui_parameters={"validatorUrl": None},
)
logger = logging.getLogger(__name__)
app.include_router(auth.router)
app.include_router(assistant.router)
app.include_router(cases.router)
app.include_router(intake.router)
app.include_router(reads.router)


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


@app.get("/", include_in_schema=False)
@app.get("/swagger", include_in_schema=False)
def swagger() -> RedirectResponse:
    """Open the local interactive API documentation."""
    return RedirectResponse("/docs")


@app.get("/health")
def health() -> HealthResponse:
    """Check that the API is running and the local data folders exist."""
    dataset_exists = (PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack").is_dir()
    return HealthResponse(
        status="ok",
        synthetic_dataset_available=dataset_exists,
        chroma_index_available=CHROMA_PATH.exists(),
    )
