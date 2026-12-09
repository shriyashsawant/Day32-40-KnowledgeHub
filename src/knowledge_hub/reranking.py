# Copy retrieved documents before attaching model scores.
from copy import deepcopy
# Cache the model so a batch does not reload its weights for every question.
from functools import lru_cache
# Import LangChain's standard document record.
from langchain_core.documents import Document
# Read the configured small cross-encoder model name.
from knowledge_hub.settings import CROSS_ENCODER_MODEL

# Load one cross-encoder model and reuse it for this process.
@lru_cache(maxsize=2)
def _load_model(model_name: str):
    # Import the optional model only when reranking is first requested.
    from sentence_transformers import CrossEncoder
    # Return the model with its downloaded weights cached by the library.
    return CrossEncoder(model_name)

# Score query-passage pairs and reorder a short candidate list.
def rerank(question: str, documents: list[Document], model_name: str = CROSS_ENCODER_MODEL) -> list[Document]:
    # Return immediately when there are no candidates to score.
    if not documents:
        return []
    # Import the model lazily so ordinary dense and BM25 search stay lightweight.
    try:
        # Load a cached cross-encoder or create it on its first requested use.
        model = _load_model(model_name)
    # Explain the extra package if it was not installed in this Conda environment.
    except ImportError as error:
        # Raise a short installation hint instead of a long Python traceback.
        raise RuntimeError("Install sentence-transformers to use cross-encoder reranking") from error
    # Pair the original question with each retrieved passage as required by CrossEncoder.
    pairs = [[question, document.page_content] for document in documents]
    # Ask the model to score each question-passage pair.
    scores = model.predict(pairs)
    # Sort candidate positions by cross-encoder score, highest first.
    ranked_positions = sorted(range(len(documents)), key=lambda position: float(scores[position]), reverse=True)
    # Start a list for score-annotated output documents.
    results = []
    # Keep the reranked list in its new best-to-worst order.
    for position in ranked_positions:
        # Copy the original passage and keep its source metadata.
        document = deepcopy(documents[position])
        # Add the cross-encoder score for transparent inspection.
        document.metadata["rerank_score"] = float(scores[position])
        # Add this passage to the reranked result list.
        results.append(document)
    # Return the reordered passages without changing the persistent collection.
    return results

