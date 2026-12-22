# Full-pipeline evaluation

Pipeline tests verify that the complete workflow moves data through the expected boundary and leaves a consistent record.

| Stage | Check | Main coverage |
|---|---|---|
| Login/API boundary | Missing JWT is rejected; role is taken from token | `tests/test_auth.py` |
| Customer intake | Validate, submit, hold, resubmit, and preserve the same request ID | `tests/test_claim_intake.py`, `tests/test_ui_workflow.py` |
| Officer registration | Complete evidence is required; registration assigns one claim ID | `tests/test_claim_intake.py`, `tests/test_ui_workflow.py` |
| Assessment | Parallel checks produce a preliminary report, checkpoint, and reviewer pause | `tests/test_assessment_api.py`, `tests/test_reliability.py` |
| Reviewer decision | Reviewer-only decision resumes the matching execution and records an audit row | `tests/test_assessment_api.py`, `tests/test_auth.py` |
| Customer follow-up | Owner reply is accepted only for the latest open request | `tests/test_followup.py` |
| Chat | Authenticated request runs tools, persists history, and returns citations | `tests/test_chat_graph.py`, `tests/test_chat_history.py`, `tests/test_chat_retrieval.py` |

Run the regression suite:

```bash
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest -q --junitxml=data/evaluation/pipeline_latest.xml
```

The latest complete suite result is stored as [JUnit XML](../../data/evaluation/pipeline_latest.xml).

Run the app startup path separately with `./run.sh`. It starts FastAPI first and waits for `/health`, which also confirms that FastAPI startup and database seeding have completed before Streamlit begins reading. Each API response includes an `X-Request-ID` for matching the UI response to the API log.

The suite uses synthetic local fixtures and mocked model responses in several tests. Passing tests prove application behavior and boundaries, not Gemini answer quality, production load capacity, or real insurance validity.
