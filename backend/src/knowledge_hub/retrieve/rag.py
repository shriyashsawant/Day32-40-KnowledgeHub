import json

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledge_hub.config.settings import CHAT_MODEL


def format_context(documents) -> str:
    """Label each benchmark passage with its source and page."""
    blocks = []
    for index, document in enumerate(documents, start=1):
        source = document.metadata.get("source_id", "unknown source")
        page = document.metadata.get("page_number", "unknown")
        citation = json.dumps({"source": source, "page": page})
        blocks.append(f"[Passage {index}] {citation}\n{document.page_content}")
    return "\n\n".join(blocks) if blocks else "No passages were retrieved."


def build_rag_chain(model=None):
    """Generate a benchmark answer using only the supplied passages."""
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
        """Pair the benchmark question with its cited context."""
        return {"question": values["question"], "context": format_context(values["documents"])}

    return RunnableLambda(prepare_prompt) | prompt | chat_model | StrOutputParser()
