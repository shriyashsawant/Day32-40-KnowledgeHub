# Use paths to handle local documents safely.
from pathlib import Path
# Import a small regular expression for simple metadata values.
import re
# Use LangChain's standard document shape across all file types.
from langchain_core.documents import Document
# Load PDF pages with page-level metadata.
from langchain_community.document_loaders import PyPDFLoader, TextLoader

# List the file suffixes this simple version understands.
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md"}

# Separate simple top-of-file metadata from Markdown document text.
def split_front_matter(text: str) -> tuple[dict, str]:
    # Keep ordinary documents unchanged when they have no opening marker.
    if not text.startswith("---\n"):
        return {}, text
    # Find the closing metadata marker after the first line.
    end = re.search(r"\n---\s*(?:\n|$)", text[4:])
    # Keep malformed metadata as visible text instead of silently dropping it.
    if end is None:
        return {}, text
    # Slice out the metadata block without including the closing marker.
    metadata_text = text[4:4 + end.start()]
    # Keep the document body after the closing marker.
    body = text[4 + end.end():].strip()
    # Start a simple flat metadata mapping for key-value lines.
    metadata = {}
    # Process each YAML-like line without introducing a YAML dependency.
    for line in metadata_text.splitlines():
        # Ignore blank lines and comment lines in the small supported format.
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        # Split once so values may safely contain colons.
        key, value = line.split(":", 1)
        # Store normalized strings that Chroma can index as metadata.
        metadata[key.strip()] = value.strip().strip("\"'")
    # Return parsed fields and the searchable body.
    return metadata, body

# Load one supported file and return its page or text documents.
def load_one_file(file_path: Path) -> list[Document]:
    # Normalize the given path and reject a missing file early.
    path = Path(file_path)
    # Tell the caller clearly when the path does not exist.
    if not path.is_file():
        raise FileNotFoundError(f"File does not exist: {path}")
    # Reject unsupported extensions instead of silently ignoring them.
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {path.suffix or '(no extension)'}")
    # Let the PDF loader keep each page as its own document.
    if path.suffix.lower() == ".pdf":
        documents = PyPDFLoader(str(path)).load()
    # Read text and Markdown as UTF-8 documents.
    else:
        documents = TextLoader(str(path), encoding="utf-8").load()
    # Derive a stable relative source name when the file is inside the project.
    try:
        source_id = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    # Keep a useful full path for sources outside the current folder.
    except ValueError:
        source_id = path.resolve().as_posix()
    # Add normalized provenance to every loaded page or text document.
    for page_index, document in enumerate(documents):
        # Preserve existing loader metadata before adding project fields.
        document.metadata = dict(document.metadata)
        # Store a source identifier that remains available after chunking.
        document.metadata["source_id"] = source_id
        # Store the filename for human-readable reports.
        document.metadata["file_name"] = path.name
        # Give older customer samples a public group when no front matter is present.
        document.metadata.setdefault("source_group", "customer")
        # Give older samples a document category for consistent metadata filters.
        document.metadata.setdefault("document_type", "customer_policy")
        # Mark undated legacy examples clearly instead of inventing an effective date.
        document.metadata.setdefault("effective_date", "unknown")
        # Keep older sample content visible to the demo employee search scope.
        document.metadata.setdefault("access_level", "public")
        # Parse flat Markdown metadata when the source is a Markdown page.
        if path.suffix.lower() == ".md":
            # Keep the actual policy body separate from front-matter fields.
            front_matter, body = split_front_matter(document.page_content)
            # Add each parsed field to the document's searchable metadata.
            document.metadata.update(front_matter)
            # Replace page text with the body while preserving the metadata block.
            document.page_content = body
        # Use one-based page numbers for readers when the PDF loader provides a page.
        if "page" in document.metadata:
            document.metadata["page_number"] = int(document.metadata["page"]) + 1
        # Use page one for a plain text file so all documents have a page field.
        else:
            document.metadata["page_number"] = page_index + 1
    # Return the original text and normalized metadata without rewriting content.
    return documents

# Load all supported documents in a directory and collect individual failures.
def load_folder(folder_path: Path) -> tuple[list[Document], list[str]]:
    # Convert the folder argument to a path.
    folder = Path(folder_path)
    # Fail early if the user supplied a missing folder.
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder does not exist: {folder}")
    # Start an empty list for successfully loaded documents.
    loaded_documents = []
    # Start an empty list for readable file-level error messages.
    failures = []
    # Visit files in name order so reports are stable between runs.
    for file_path in sorted(folder.rglob("*")):
        # Ignore subfolders and unsupported suffixes before loading.
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        # Try each file independently so one bad file does not hide good files.
        try:
            # Append every page or text document from this file.
            loaded_documents.extend(load_one_file(file_path))
        # Record useful errors without pretending the file was ingested.
        except Exception as error:
            # Include the source path and underlying reason in the report.
            failures.append(f"{file_path}: {error}")
    # Return both successful documents and explicit failures.
    return loaded_documents, failures

