# Import the LangChain vector store wrapper for Chroma.
from langchain_chroma import Chroma
# Import the configured Gemini text embedding implementation.
from langchain_google_genai import GoogleGenerativeAIEmbeddings
# Import paths for the local persistent database directory.
from pathlib import Path
# Read environment-based project settings.
from knowledge_hub.config.settings import CHROMA_COLLECTION, CHROMA_PATH, EMBEDDING_MODEL

# Create the embedding provider used for both source chunks and queries.
def make_embeddings() -> GoogleGenerativeAIEmbeddings:
    # Use the same model name for indexing and search to keep vector dimensions compatible.
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)

# Open an existing collection or create a new persistent collection.
def open_vector_store(embeddings=None, collection_name: str | None = None) -> Chroma:
    # Create the local database folder if it has not been created yet.
    Path(CHROMA_PATH).mkdir(parents=True, exist_ok=True)
    # Reuse a caller-provided provider or build the configured Gemini provider.
    embedding_provider = embeddings or make_embeddings()
    # Connect to the persistent collection stored on disk.
    return Chroma(collection_name=collection_name or CHROMA_COLLECTION, embedding_function=embedding_provider, persist_directory=str(CHROMA_PATH))

# Replace the collection contents with the supplied final chunks.
def replace_collection(chunks, embeddings=None) -> Chroma:
    # Connect to the persistent collection before changing its contents.
    store = open_vector_store(embeddings)
    # Read existing identifiers so the same collection can be safely rebuilt.
    existing = store.get(include=[])
    # Remove old records so repeat runs do not duplicate sample documents.
    if existing.get("ids"):
        store.delete(ids=existing["ids"])
    # Add each final chunk, creating one embedding vector per chunk.
    if chunks:
        store.add_documents(chunks)
    # Return the collection for verification or immediate search.
    return store

