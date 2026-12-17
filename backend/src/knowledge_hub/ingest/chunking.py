"""Split documents into passages while carrying their page metadata forward."""

import math
import re

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def recursive_chunks(documents: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_size must be positive and chunk_overlap must be smaller")
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_documents(documents)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def semantic_chunks(
    documents: list[Document], embeddings, similarity_threshold: float = 0.72
) -> list[Document]:
    output = []
    for document in documents:
        sentences = _sentences(document.page_content)
        if len(sentences) < 2:
            output.append(Document(page_content=document.page_content, metadata=dict(document.metadata)))
            continue
        vectors = embeddings.embed_documents(sentences)
        current_group = [sentences[0]]
        for index in range(1, len(sentences)):
            left = vectors[index - 1]
            right = vectors[index]
            left_length = math.sqrt(sum(value * value for value in left))
            right_length = math.sqrt(sum(value * value for value in right))
            denominator = left_length * right_length
            similarity = sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0
            if similarity >= similarity_threshold:
                current_group.append(sentences[index])
            else:
                output.append(
                    Document(page_content=" ".join(current_group), metadata=dict(document.metadata))
                )
                current_group = [sentences[index]]
        output.append(Document(page_content=" ".join(current_group), metadata=dict(document.metadata)))
    return output
