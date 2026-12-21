"""Read local PDFs, text and Markdown into LangChain documents."""

import hashlib
import re
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_core.documents import Document

from knowledge_hub.config.settings import PROJECT_ROOT

CLAIMS_FOLDER = PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack" / "rag_documents"
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md"}


def split_front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    end = re.search(r"\n---\s*(?:\n|$)", text[4:])
    if end is None:
        return {}, text
    metadata_text = text[4 : 4 + end.start()]
    body = text[4 + end.end() :].strip()
    metadata = {}
    for line in metadata_text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")
    return metadata, body


def load_one_file(file_path: Path) -> list[Document]:
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File does not exist: {path}")
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {path.suffix or '(no extension)'}")
    if path.suffix.lower() == ".pdf":
        documents = PyPDFLoader(str(path)).load()
    else:
        documents = TextLoader(str(path), encoding="utf-8").load()
    try:
        source_id = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        source_id = path.resolve().as_posix()
    for page_index, document in enumerate(documents):
        document.metadata = dict(document.metadata)
        document.metadata["source_id"] = source_id
        document.metadata["file_name"] = path.name
        document.metadata.setdefault("source_group", "customer")
        document.metadata.setdefault("document_type", "customer_policy")
        document.metadata.setdefault("effective_date", "unknown")
        document.metadata.setdefault("access_level", "public")
        if path.suffix.lower() == ".md":
            front_matter, body = split_front_matter(document.page_content)
            document.metadata.update(front_matter)
            document.page_content = body
        if "page" in document.metadata:
            document.metadata["page_number"] = int(document.metadata["page"]) + 1
        else:
            document.metadata["page_number"] = page_index + 1
    return documents


def pdf_fingerprint(path: Path) -> bytes:
    """Identify identical PDF files even when a copy has a different name."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").digest()


def load_folder(folder_path: Path) -> tuple[list[Document], list[str]]:
    folder = Path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder does not exist: {folder}")
    # The dedicated claims loader adds document IDs and role restrictions.
    claims_pdfs = {pdf_fingerprint(path) for path in CLAIMS_FOLDER.rglob("*.pdf")}
    loaded_documents = []
    failures = []
    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        try:
            if file_path.suffix.lower() == ".pdf" and pdf_fingerprint(file_path) in claims_pdfs:
                continue
            loaded_documents.extend(load_one_file(file_path))
        except Exception as error:
            failures.append(f"{file_path}: {error}")
    return loaded_documents, failures
