# Retrieval and grounded answers

## Goal

Find useful passages using dense and keyword retrieval, combine their rankings, and answer using only retrieved evidence.

## What was implemented

Dense search compares vector meanings. BM25 compares words. Reciprocal Rank Fusion (RRF) combines their ranked lists. The answer chain sends the question and cited passages to Gemini. The evaluator reports Recall@K, MRR, MAP, and latency; an optional judge measures generated answer quality.

## Why

Vector search can find paraphrases, while keyword search can find exact names and phrases. Combining them covers both cases. Keeping source/page data lets a person check where an answer came from.

## Flow

```mermaid
flowchart TD
    Q[Question] --> V[Vector search]
    Q --> B[BM25 word search]
    V --> F[Combine ranked results]
    B --> F
    F --> A[Grounded answer with citations]
    V --> E[Retrieval scorecard]
    B --> E
    F --> E
```

## Main code and commands

- `backend/src/knowledge_hub/retrieve/retrieval.py` runs dense/BM25 search and RRF.
- `backend/src/knowledge_hub/retrieve/rag.py` builds a prompt with source-backed context.
- The current tree has no standalone evaluation or answer-judge command.

```bash
python -m backend.scripts.ask --question "How long may a customer return an item?"
python -m backend.scripts.search --query "How long may a customer return an item?"
```

## Why the answer is grounded

The prompt receives passages with their source labels and tells the model to answer from those passages or say when the evidence is missing. The returned citations and source chunks are exposed so the result can be checked. The model can still make mistakes, so a citation is a pointer to inspect, not proof by itself.

## Keep in mind

Cross-encoder reranking and a standalone evaluation CLI are not part of the current refactored tree. Retrieval and generated answers still need human verification.
