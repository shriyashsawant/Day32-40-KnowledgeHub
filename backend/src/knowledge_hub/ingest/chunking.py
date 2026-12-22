from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def recursive_chunks(documents: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    """Split PDF pages recursively while retaining their citation and access metadata."""
    if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_size must be positive and chunk_overlap must be smaller")
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_documents(documents)
