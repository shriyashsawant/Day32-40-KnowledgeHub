"""Use the same Gemini embedding model for indexing and queries."""

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from knowledge_hub.config.settings import EMBEDDING_MODEL


def make_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
