"""Standalone answer chain for the CLI and evaluation. Live chat uses claims_rag.py."""

import json

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledge_hub.config.settings import CHAT_MODEL
from knowledge_hub.retrieve.metadata import metadata_search
from knowledge_hub.retrieve.reliability import citation_fallback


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
                "Answer only with facts supported by the supplied context. Before responding, check each factual sentence against it and remove or qualify unsupported claims. If the context is missing, conflicting, or insufficient, state what is unknown instead of guessing. Cite the relevant passage as [source, page] beside each supported claim. Never invent sources or use outside knowledge.",
            ),
            ("human", "Context:\n{context}\n\nOriginal question:\n{question}"),
        ]
    )
    def prepare_prompt(values):
        return {"question": values["question"], "context": format_context(values["documents"])}

    return RunnableLambda(prepare_prompt) | prompt | chat_model | StrOutputParser()


def answer_question(
    question: str,
    limit: int = 5,
    model=None,
    store=None,
    retrieval_query: str | None = None,
    metadata_filters: dict | None = None,
    allowed_groups: list[str] | None = None,
) -> dict:
    if not question.strip():
        raise ValueError("Question cannot be empty")
    if limit < 1:
        raise ValueError("limit must be at least 1")
    search_query = retrieval_query or question
    selected_documents = metadata_search(
        search_query, limit, metadata_filters, allowed_groups, store
    )
    sources = [
        {
            "source": document.metadata.get("source_id", "unknown"),
            "page": document.metadata.get("page_number", "unknown"),
        }
        for document in selected_documents
    ]
    chain = build_rag_chain(model)
    generation_available = True
    try:
        answer = chain.invoke(
            {"question": question, "documents": selected_documents}, config={"timeout": 10}
        )
    except Exception as error:
        answer = citation_fallback(sources, error)["answer"]
        generation_available = False
    return {
        "question": question,
        "retrieval_query": search_query,
        "answer": answer,
        "sources": sources,
        "retrieved_chunks": selected_documents,
        "generation_available": generation_available,
    }


def rag_answer(question: str, limit: int = 5) -> dict:
    return answer_question(question, limit=limit)
