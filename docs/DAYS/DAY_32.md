# Day 32 — Load and store documents

## Goal

Turn a folder of text and PDF files into small searchable passages, keep the source details with each passage, and store the vectors on disk.

## What was implemented

The loader reads PDF, TXT, and Markdown files. The chunker splits long text into overlapping pieces. The vector-store helper embeds each piece and stores the text, embedding, and metadata in Chroma. The CLI provides ingestion and search commands. The small experiments compare recursive and semantic chunking.

## Why

Search works better when it handles focused passages instead of entire long files. Overlap helps keep a sentence's context when a split occurs. Metadata lets later answers say which file and page supplied the evidence. Saving Chroma means you do not need to rebuild the index each time you search.

## Follow the data

```mermaid
flowchart LR
    A[PDF / TXT / Markdown] --> B[Load text and source details]
    B --> C[Split into overlapping chunks]
    C --> D[Turn chunks into vectors]
    D --> E[Save in Chroma]
    E --> F[Search and show source]
```

## Main code

- `src/knowledge_hub/loaders.py` reads supported files and standardizes source/page metadata.
- `src/knowledge_hub/chunking.py` contains the easy recursive splitter and the semantic experiment.
- `src/knowledge_hub/vector_store.py` opens the persistent Chroma collection.
- `scripts/ingest.py` and `scripts/search.py` are the two basic commands.

## Run it

```bash
python3.13 -m scripts.ingest --path sample_docs --chunking recursive
python3.13 -m scripts.search --query "How long may a customer return an item?"
```

Gemini embeddings need the configured Google API key. The project includes an example environment file; keep the real `.env` private.

## What to check

Ingestion prints how many files and chunks were stored. Search prints matching passages with source metadata. The data is under `data/chroma/` and is excluded from Git.

## Keep in mind

Chunks that are too small lose context; chunks that are too large mix unrelated details. Semantic splitting is an experiment, not an automatic guarantee of better retrieval. The full synthetic insurance pack is also ingested by `scripts/ingest_claims_pack.py` for the integrated claims demo.
