# Import pytest for checking explicit unsupported-file errors.
import pytest
# Import the single-file loader.
from knowledge_hub.ingest.document_loaders import load_one_file

# Check that unsupported files fail with a helpful message.
def test_unsupported_file_has_clear_error(tmp_path):
    # Create a real file with an unsupported extension.
    file_path = tmp_path / "notes.csv"
    # Write a small content payload to the temporary file.
    file_path.write_text("a,b", encoding="utf-8")
    # Confirm the loader identifies the unsupported suffix.
    with pytest.raises(ValueError, match="Unsupported file type"):
        load_one_file(file_path)

# Check that missing sources are not treated as ingested.
def test_missing_file_has_clear_error(tmp_path):
    # Point to a path that does not exist.
    missing_file = tmp_path / "missing.txt"
    # Confirm the loader reports the missing source directly.
    with pytest.raises(FileNotFoundError, match="File does not exist"):
        load_one_file(missing_file)

# Check that flat Markdown front matter becomes searchable metadata rather than document text.
def test_markdown_front_matter_is_preserved_as_metadata(tmp_path):
    # Create a small enterprise Markdown policy with the project phase fields.
    file_path = tmp_path / "remote_work.md"
    # Write the metadata header and a short policy body.
    file_path.write_text("---\nsource_group: hr\ndocument_type: employee_policy\neffective_date: 2026-01-01\n---\nEmployees may work remotely.", encoding="utf-8")
    # Load the policy using the shared document loader.
    documents = load_one_file(file_path)
    # Confirm metadata values survived loading and normalization.
    assert documents[0].metadata["source_group"] == "hr"
    # Confirm type and date metadata were also captured.
    assert documents[0].metadata["document_type"] == "employee_policy"
    # Confirm front matter was removed from the searchable body.
    assert documents[0].page_content == "Employees may work remotely."
    # Confirm older documents receive a safe default group.
    assert documents[0].metadata["effective_date"] == "2026-01-01"



def test_general_ingestion_skips_renamed_claims_pdfs(tmp_path):
    from knowledge_hub.ingest.document_loaders import CLAIMS_FOLDER, load_folder
    from knowledge_hub.ingest.index_documents import ingest_folder

    original = next(CLAIMS_FOLDER.rglob("*.pdf"))
    (tmp_path / "renamed.pdf").write_bytes(original.read_bytes())
    # A claims-only folder must never replace the existing general collection.
    with pytest.raises(ValueError, match="ingest_claims_pack"):
        ingest_folder(tmp_path)
    (tmp_path / "guide.md").write_text("General guide", encoding="utf-8")
    pages, errors = load_folder(tmp_path)
    assert not errors
    assert [page.page_content for page in pages] == ["General guide"]
    assert load_one_file(original)


def test_general_ingestion_cannot_overwrite_claims(tmp_path, monkeypatch):
    from knowledge_hub.ingest import index_documents as service

    monkeypatch.setattr(service, "CHROMA_COLLECTION", service.CLAIMS_COLLECTION)
    with pytest.raises(ValueError, match="separate CHROMA_COLLECTION"):
        service.ingest_folder(tmp_path)
