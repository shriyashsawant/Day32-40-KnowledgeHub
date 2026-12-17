import json

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnableParallel
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledge_hub.config.settings import CHAT_MODEL
from knowledge_hub.retrieve.metadata import metadata_search
from knowledge_hub.retrieve.reliability import citation_fallback
from knowledge_hub.retrieve.retrieval import dense_search, hybrid_search, sparse_search


def format_context(documents) -> str:
    blocks = []
    for index, document in enumerate(documents, start=1):
        source = document.metadata.get("source_id", "unknown source")
        page = document.metadata.get("page_number", "unknown")
        citation = json.dumps({"source": source, "page": page})
        blocks.append(f"[Passage {index}] {citation}\n{document.page_content}")
    return "\n\n".join(blocks) if blocks else "No passages were retrieved."


def build_rag_chain(model=None):
    chat_model = model or ChatGoogleGenerativeAI(
        model=CHAT_MODEL, temperature=0, timeout=10, max_retries=2
    )
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Answer using only the supplied context. If it does not answer the question, say you do not know from these documents. Cite supporting passages as [source, page]. Do not invent sources.",
            ),
            ("human", "Context:\n{context}\n\nOriginal question:\n{question}"),
        ]
    )
    input_fields = RunnableParallel(
        context=RunnableLambda(lambda values: format_context(values["documents"])),
        question=RunnableLambda(lambda values: values["question"]),
    )
    return input_fields | prompt | chat_model | StrOutputParser()


def answer_question(
    question: str,
    mode: str = "hybrid",
    limit: int = 5,
    model=None,
    store=None,
    retrieval_query: str | None = None,
    metadata_filters: dict | None = None,
    allowed_groups: list[str] | None = None,
) -> dict:
    if not question.strip():
        raise ValueError("Question cannot be empty")
    if mode not in {"dense", "sparse", "hybrid"}:
        raise ValueError("mode must be 'dense', 'sparse', or 'hybrid'")
    if limit < 1:
        raise ValueError("limit must be at least 1")
    search_query = retrieval_query or question
    candidate_limit = limit
    if metadata_filters is not None or allowed_groups is not None:
        documents = metadata_search(
            search_query, candidate_limit, metadata_filters, allowed_groups, store
        )
    elif mode == "dense":
        documents = dense_search(search_query, candidate_limit, store)
    elif mode == "sparse":
        documents = sparse_search(search_query, candidate_limit, store)
    else:
        documents = hybrid_search(search_query, candidate_limit, candidate_limit, store)
    selected_documents = documents[:limit]
    chain = build_rag_chain(model)
    generation_available = True
    try:
        answer = chain.invoke(
            {"question": question, "documents": selected_documents}, config={"timeout": 10}
        )
    except Exception as error:
        citations = [
            {
                "source": document.metadata.get("source_id", "unknown"),
                "page": document.metadata.get("page_number", "unknown"),
            }
            for document in selected_documents
        ]
        fallback = citation_fallback(citations, error)
        answer = fallback["answer"]
        generation_available = False
    sources = [
        {
            "source": document.metadata.get("source_id", "unknown"),
            "page": document.metadata.get("page_number", "unknown"),
        }
        for document in selected_documents
    ]
    return {
        "question": question,
        "retrieval_query": search_query,
        "answer": answer,
        "sources": sources,
        "retrieved_chunks": selected_documents,
        "generation_available": generation_available,
    }


def rag_answer(question: str, mode: str = "hybrid", limit: int = 5) -> dict:
    return answer_question(question, mode=mode, limit=limit)
