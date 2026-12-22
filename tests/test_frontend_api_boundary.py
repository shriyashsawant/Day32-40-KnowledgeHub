from pathlib import Path


def test_streamlit_files_do_not_import_database_services():
    """All SQLite reads and writes from the UI must go through FastAPI."""
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    for file_path in frontend.rglob("*.py"):
        source = file_path.read_text(encoding="utf-8")
        assert "knowledge_hub.data" not in source, file_path
        assert "knowledge_hub.claims" not in source, file_path
