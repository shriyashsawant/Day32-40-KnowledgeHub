# Import regular expressions for a simple keyword tokenizer.
import re
# Copy documents before adding diagnostic scores to their metadata.
from copy import deepcopy
# Import the standard LangChain document type.
from langchain_core.documents import Document
# Import BM25, a simple sparse keyword-ranking algorithm.
from rank_bm25 import BM25Okapi
# Reuse the persistent vector collection from Day 32.
from knowledge_hub.vector_store import open_vector_store

# Convert text to lowercase words and preserve simple ID-like tokens.
def tokenize(text: str) -> list[str]:
    # Find words and identifiers such as POLICY-42 or item_17.
    return re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", text.lower())

# Create a stable key so the same passage from two search methods is counted once.
def document_key(document: Document) -> tuple[str, str, str]:
    # Use provenance and text so duplicates from dense and sparse search align.
    return (str(document.metadata.get("source_id", "")), str(document.metadata.get("page_number", "")), document.page_content)

# Retrieve passages by vector similarity using the original question.
def dense_search(question: str, limit: int = 8, store=None, metadata_filter: dict | None = None) -> list[Document]:
    # Open the saved Day 32 Chroma collection when a store was not supplied.
    vector_store = store or open_vector_store()
    # Get the closest passages while keeping metadata for citations.
    matches = vector_store.similarity_search_with_score(question, k=limit, filter=metadata_filter)
    # Copy each document and retain its raw distance for debugging.
    documents = []
    # Walk through each matched passage and score.
    for document, distance in matches:
        # Copy the document so diagnostics do not mutate the stored object.
        result = deepcopy(document)
        # Attach the vector distance as transparent diagnostic metadata.
        result.metadata["dense_distance"] = float(distance)
        # Save the document in relevance order.
        documents.append(result)
    # Return nearest passages first, as Chroma provided them.
    return documents

# Retrieve passages using BM25 keyword matching over stored chunk text.
def sparse_search(question: str, limit: int = 8, store=None, metadata_filter: dict | None = None) -> list[Document]:
    # Open the persistent collection when the caller did not pass one in.
    vector_store = store or open_vector_store()
    # Read chunk text and metadata without downloading vector arrays.
    records = vector_store.get(include=["documents", "metadatas"], where=metadata_filter)
    # Read document text and metadata arrays from Chroma's result.
    texts = records.get("documents") or []
    # Read source metadata for those same document rows.
    metadatas = records.get("metadatas") or []
    # Turn every stored passage into one BM25 token list.
    tokenized_corpus = [tokenize(text or "") for text in texts]
    # Skip ranking if the collection is empty or all documents have no words.
    if not tokenized_corpus or not any(tokenized_corpus):
        return []
    # Build BM25's in-memory index over the collection's chunks.
    index = BM25Okapi(tokenized_corpus)
    # Tokenize the original question without rewriting it.
    query_words = tokenize(question)
    # Return no results for a query without searchable terms.
    if not query_words:
        return []
    # Score every chunk against the question's terms.
    scores = index.get_scores(query_words)
    # Sort row numbers by score from highest to lowest.
    ranked_rows = sorted(range(len(scores)), key=lambda row: scores[row], reverse=True)
    # Start a list for passages that share at least one query keyword.
    documents = []
    # Visit ranked rows and skip only passages with no keyword overlap.
    # Tiny corpora can give BM25 negative IDF values, so a positive-score
    # threshold would incorrectly discard every useful result.
    for row in ranked_rows:
        # Ignore rows that do not contain any word from the original question.
        if not set(query_words).intersection(tokenized_corpus[row]):
            continue
        # Rebuild the standard LangChain document and copy its metadata.
        document = Document(page_content=texts[row] or "", metadata=dict(metadatas[row] or {}))
        # Add a BM25 score so learners can inspect keyword ranking.
        document.metadata["bm25_score"] = float(scores[row])
        # Add the passage in its BM25 order.
        documents.append(document)
        # Stop after collecting the requested number of keyword matches.
        if len(documents) >= limit:
            break
    # Return only the best keyword matches.
    return documents

# Merge ranked lists with Reciprocal Rank Fusion without comparing raw scores.
def reciprocal_rank_fusion(*ranked_lists: list[Document], rank_constant: int = 60) -> list[Document]:
    # Keep one copied document per unique source passage.
    merged = {}
    # Keep the combined RRF score separately for each passage key.
    fused_scores = {}
    # Process each search method's ranking independently.
    for ranked_list in ranked_lists:
        # Start ranks at one because a first-place result receives 1/(k+1).
        for rank, document in enumerate(ranked_list, start=1):
            # Build a stable identity for deduplication.
            key = document_key(document)
            # Keep the first copy of the passage and its original metadata.
            merged.setdefault(key, deepcopy(document))
            # Add this ranking's reciprocal-rank contribution.
            fused_scores[key] = fused_scores.get(key, 0.0) + 1.0 / (rank_constant + rank)
    # Sort passage keys by their total reciprocal-rank contribution.
    ordered_keys = sorted(fused_scores, key=fused_scores.get, reverse=True)
    # Attach the combined score to each output passage for diagnostics.
    results = []
    # Build the final deduplicated ranking.
    for key in ordered_keys:
        # Fetch the saved copy of this passage.
        document = merged[key]
        # Add the RRF score without replacing dense or sparse diagnostics.
        document.metadata["rrf_score"] = fused_scores[key]
        # Keep the passage in combined rank order.
        results.append(document)
    # Return the combined list, with duplicates removed.
    return results

# Combine dense vectors and BM25 keywords for one question.
def hybrid_search(question: str, limit: int = 8, candidate_limit: int = 20, store=None, metadata_filter: dict | None = None) -> list[Document]:
    # Use the same collection instance for both retrieval methods.
    vector_store = store or open_vector_store()
    # Collect vector-nearest passages from the unchanged question.
    dense_results = dense_search(question, candidate_limit, vector_store, metadata_filter)
    # Collect BM25 keyword matches from that same question.
    sparse_results = sparse_search(question, candidate_limit, vector_store, metadata_filter)
    # Combine the two ordered lists by rank, not incomparable raw scores.
    combined = reciprocal_rank_fusion(dense_results, sparse_results)
    # Return only the requested number of combined passages.
    return combined[:limit]

