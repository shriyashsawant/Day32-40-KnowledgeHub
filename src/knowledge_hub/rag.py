# Import JSON utilities to render source metadata safely in the prompt.
import json
# Import Gemini's LangChain chat model.
from langchain_google_genai import ChatGoogleGenerativeAI
# Import a prompt template for the grounded answer.
from langchain_core.prompts import ChatPromptTemplate
# Import small LangChain runnables for composing the chain.
from langchain_core.runnables import RunnableLambda, RunnableParallel
# Convert the final model message into plain text.
from langchain_core.output_parsers import StrOutputParser
# Import the chat model configuration.
from knowledge_hub.settings import CHAT_MODEL
# Import baseline and hybrid retrieval functions.
from knowledge_hub.retrieval import dense_search, hybrid_search, sparse_search
# Import the optional cross-encoder reranker.
from knowledge_hub.reranking import rerank
# Import Day 34 metadata filtering for scoped conversational retrieval.
from knowledge_hub.metadata import metadata_search
# Import the citation-preserving response used when Gemini is unavailable.
from knowledge_hub.day39_reliability import citation_fallback

# Format every retrieved passage with source and page labels for citations.
def format_context(documents) -> str:
    # Start a list for the passage blocks included in the prompt.
    blocks = []
    # Keep each passage separate so the model can cite a specific source.
    for index, document in enumerate(documents, start=1):
        # Read the normalized source identifier or show a clear fallback.
        source = document.metadata.get("source_id", "unknown source")
        # Read the human-friendly page number when it exists.
        page = document.metadata.get("page_number", "unknown")
        # Serialize the citation fields with JSON escaping for safe prompt formatting.
        citation = json.dumps({"source": source, "page": page})
        # Add an indexed passage and explicit citation metadata.
        blocks.append(f"[Passage {index}] {citation}\n{document.page_content}")
    # Join passages with spacing so each source is easy to distinguish.
    return "\n\n".join(blocks) if blocks else "No passages were retrieved."

# Create the simple chain using LangChain's runnable composition pattern.
def build_rag_chain(model=None):
    # Use an injected model for a no-network demo or the configured Gemini model normally.
    chat_model = model or ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0, timeout=10, max_retries=2)
    # Tell the model to answer only from evidence and show citations.
    prompt = ChatPromptTemplate.from_messages([
        ("system", "Answer using only the supplied context. If it does not answer the question, say you do not know from these documents. Cite supporting passages as [source, page]. Do not invent sources."),
        ("human", "Context:\n{context}\n\nOriginal question:\n{question}"),
    ])
    # Build context and preserve the original user question as separate prompt fields.
    input_fields = RunnableParallel(
        context=RunnableLambda(lambda values: format_context(values["documents"])),
        question=RunnableLambda(lambda values: values["question"]),
    )
    # Compose input mapping, prompt, chat model, and plain-text output parser.
    return input_fields | prompt | chat_model | StrOutputParser()

# Retrieve passages and answer one question with citations and debug output.
def answer_question(question: str, mode: str = "hybrid", limit: int = 5, rerank_candidates: bool = False, model=None, store=None, retrieval_query: str | None = None, metadata_filters: dict | None = None, allowed_groups: list[str] | None = None) -> dict:
    # Reject blank questions before retrieval or model calls.
    if not question.strip():
        raise ValueError("Question cannot be empty")
    # Reject unknown retrieval choices with a small set of supported names.
    if mode not in {"dense", "sparse", "hybrid"}:
        raise ValueError("mode must be 'dense', 'sparse', or 'hybrid'")
    # Reject non-positive result counts before making a request.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    # Keep the original question for generation while allowing Day 34 to add context for search.
    search_query = retrieval_query or question
    # Use a larger candidate pool when the cross-encoder needs options to reorder.
    candidate_limit = max(limit * 4, limit) if rerank_candidates else limit
    # Apply Day 34 metadata and access constraints whenever a scope was supplied.
    if metadata_filters is not None or allowed_groups is not None:
        # Search only inside the caller's explicit scope before generation sees text.
        documents = metadata_search(search_query, candidate_limit, metadata_filters, allowed_groups, store)
    # Search using dense vectors when the caller requested the dense baseline.
    elif mode == "dense":
        documents = dense_search(search_query, candidate_limit, store)
    # Use BM25 if the learner requests sparse keyword search.
    elif mode == "sparse":
        documents = sparse_search(search_query, candidate_limit, store)
    # Combine dense and BM25 rankings by RRF for the default hybrid path.
    else:
        documents = hybrid_search(search_query, candidate_limit, candidate_limit, store)
    # Reorder the short candidate set only when explicitly requested.
    if rerank_candidates:
        documents = rerank(search_query, documents)
    # Keep only the requested number of passages for the prompt.
    selected_documents = documents[:limit]
    # Create the chain once for this answer, or use the caller's test model.
    chain = build_rag_chain(model)
    # Track whether Gemini completed the generation step successfully.
    generation_available = True
    # Pass both the unchanged question and retrieved chunks to the chain.
    try:
        # Bound the model call; the model wrapper allows at most two retries.
        answer = chain.invoke({"question": question, "documents": selected_documents}, config={"timeout": 10})
    except Exception as error:
        # Keep retrieved citations visible when generation fails or times out.
        citations = [{"source": document.metadata.get("source_id", "unknown"), "page": document.metadata.get("page_number", "unknown")} for document in selected_documents]
        fallback = citation_fallback(citations, error)
        answer = fallback["answer"]
        generation_available = False
    # Build source citations from the exact chunks shown to the model.
    sources = [{"source": document.metadata.get("source_id", "unknown"), "page": document.metadata.get("page_number", "unknown")} for document in selected_documents]
    # Return answer, references, and passages so the retrieval can be debugged.
    return {"question": question, "retrieval_query": search_query, "answer": answer, "sources": sources, "retrieved_chunks": selected_documents, "generation_available": generation_available}

# Keep the familiar assignment name as a wrapper around the shared answer flow.
def rag_answer(question: str, mode: str = "hybrid", limit: int = 5, rerank_candidates: bool = False) -> dict:
    # Delegate retrieval and grounded generation to the shared implementation.
    return answer_question(question, mode=mode, limit=limit, rerank_candidates=rerank_candidates)

