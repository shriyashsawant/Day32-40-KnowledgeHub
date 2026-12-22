from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document


def load_one_file(file_path: Path) -> list[Document]:
    """Load a claims PDF and assign one-based page numbers for citations."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File does not exist: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Unsupported file type: {path.suffix or '(no extension)'}")
    pages = PyPDFLoader(str(path)).load()
    for index, page in enumerate(pages):
        page.metadata["page_number"] = int(page.metadata.get("page", index)) + 1
        page.metadata["file_name"] = path.name
    return pages
