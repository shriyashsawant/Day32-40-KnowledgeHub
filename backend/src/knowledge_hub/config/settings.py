# Read environment variables from the operating system and the local .env file.
import os
# Build file-system paths in a platform-independent way.
from pathlib import Path
# Load local development settings without hard-coding secrets.
from dotenv import load_dotenv

# Find the project root from this file's location.
PROJECT_ROOT = Path(__file__).resolve().parents[4]
# Load the optional private .env file from the project root.
load_dotenv(PROJECT_ROOT / ".env")
# Read the Gemini embedding model or use the documented default.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
# Read the Gemini chat model or use the lightweight default.
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
# Read the database folder or use the project's local data folder.
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(PROJECT_ROOT / "data" / "chroma")))
# Store app-owned SQLite tables and LangGraph checkpoints in one database file.
SQLITE_DB_PATH = Path(
    os.getenv("SQLITE_DB_PATH", str(PROJECT_ROOT / "data" / "knowledgehub.sqlite"))
)
# Read the collection name or use the stable project default.
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "knowledgehub")
# Read the splitter choice or default to the simple recursive splitter.
CHUNKING_STRATEGY = os.getenv("CHUNKING_STRATEGY", "recursive")
# Read a chunk size and convert it to an integer.
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "700"))
# Read overlap and convert it to an integer.
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
# Demo credentials can be overridden in the local .env file.
OFFICER_USERNAME = os.getenv("OFFICER_USERNAME", "officer")
OFFICER_PASSWORD = os.getenv("OFFICER_PASSWORD", "officer")
REVIEWER_USERNAME = os.getenv("REVIEWER_USERNAME", "reviewer")
REVIEWER_PASSWORD = os.getenv("REVIEWER_PASSWORD", "reviewer")
CUSTOMER_USERNAME = os.getenv("CUSTOMER_USERNAME", "customer")
CUSTOMER_PASSWORD = os.getenv("CUSTOMER_PASSWORD", "customer")
# Replace this development default before exposing the API outside localhost.
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "knowledgehub-local-demo-secret-change-me")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
