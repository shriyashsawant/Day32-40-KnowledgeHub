import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[4]
load_dotenv(PROJECT_ROOT / ".env")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(PROJECT_ROOT / "data" / "chroma")))
SQLITE_DB_PATH = Path(
    os.getenv("SQLITE_DB_PATH", str(PROJECT_ROOT / "data" / "knowledgehub.sqlite"))
)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "700"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

OFFICER_USERNAME = os.getenv("OFFICER_USERNAME", "officer")
OFFICER_PASSWORD = os.getenv("OFFICER_PASSWORD", "officer")
REVIEWER_USERNAME = os.getenv("REVIEWER_USERNAME", "reviewer")
REVIEWER_PASSWORD = os.getenv("REVIEWER_PASSWORD", "reviewer")
CUSTOMER_USERNAME = os.getenv("CUSTOMER_USERNAME", "customer")
CUSTOMER_PASSWORD = os.getenv("CUSTOMER_PASSWORD", "customer")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "knowledgehub-local-demo-secret-change-me")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

ROLE_ACCESS_LEVELS = {
    "customer": ("shared",),
    "claims_officer": ("shared", "claims_officer"),
    "claims_reviewer": ("shared", "claims_officer", "claims_reviewer"),
}
