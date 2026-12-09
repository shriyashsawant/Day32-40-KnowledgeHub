# Read environment variables from the operating system and the local .env file.
import os
# Build file-system paths in a platform-independent way.
from pathlib import Path
# Load local development settings without hard-coding secrets.
from dotenv import load_dotenv

# Find the project root from this file's location.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Load the optional private .env file from the project root.
load_dotenv(PROJECT_ROOT / ".env")
# Read the Gemini embedding model or use the documented default.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
# Read the Gemini chat model or use the lightweight default.
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
# Read the optional cross-encoder model name.
CROSS_ENCODER_MODEL = os.getenv("CROSS_ENCODER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
# Read the database folder or use the project's local data folder.
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(PROJECT_ROOT / "data" / "chroma")))
# Read the collection name or use the stable project default.
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "knowledgehub")
# Read the splitter choice or default to the simple recursive splitter.
CHUNKING_STRATEGY = os.getenv("CHUNKING_STRATEGY", "recursive")
# Read a chunk size and convert it to an integer.
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "700"))
# Read overlap and convert it to an integer.
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

