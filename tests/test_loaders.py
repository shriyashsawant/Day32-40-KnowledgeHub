import pytest

from knowledge_hub.ingest.loaders import load_one_file


def test_unsupported_file_has_clear_error(tmp_path):
    file_path = tmp_path / "notes.csv"
    file_path.write_text("a,b", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported file type"):
        load_one_file(file_path)


def test_missing_file_has_clear_error(tmp_path):
    missing_file = tmp_path / "missing.pdf"
    with pytest.raises(FileNotFoundError, match="File does not exist"):
        load_one_file(missing_file)
