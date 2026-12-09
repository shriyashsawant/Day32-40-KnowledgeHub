# Day 33 — Search and answer with evidence

## Goal

Find useful passages in two simple ways, combine the results, optionally rerank them, and answer using only the retrieved evidence.

## What was implemented

Dense search compares vector meanings. BM25 compares words. Reciprocal Rank Fusion (RRF) combines their ranked lists. An optional cross-encoder scores the short candidate list against the original question. The answer chain sends the question and cited passages to Gemini. The evaluator reports Recall@K, MRR, MAP, and latency; an optional judge measures generated answer quality.

## Why

Vector search can find paraphrases, while keyword search can find exact names and phrases. Combining them covers both cases. Reranking spends more time only on a small shortlist. Keeping source/page data lets a person check where an answer came from.

## Flow

```mermaid
flowchart TD
    Q[Question] --> V[Vector search]
    Q --> B[BM25 word search]
    V --> F[Combine ranked results]
    B --> F
    F --> R[Optional cross-encoder rerank]
    R --> A[Grounded answer with citations]
    V --> E[Retrieval scorecard]
    B --> E
    F --> E
    R --> E
```

## Main code and commands

- `retrieval.py` runs dense/BM25 search and RRF.
- `reranking.py` contains the optional cross-encoder step.
- `rag.py` builds a prompt with the unchanged question and source-backed context.
- `evaluation.py` calculates retrieval metrics; `answer_judge.py` is the optional model-based check.

```bash
python3.13 -m scripts.ask --question "How long may a customer return an item?"
HF_HOME=.cache/huggingface python3.13 -m scripts.ask --question "How long may a customer return an item?" --mode hybrid --rerank
python3.13 -m scripts.evaluate --k 5
```

## Why the answer is grounded

The prompt receives passages with their source labels and tells the model to answer from those passages or say when the evidence is missing. The returned citations and source chunks are exposed so the result can be checked. The model can still make mistakes, so a citation is a pointer to inspect, not proof by itself.

## Keep in mind

Reranking is an optional Day 33 course exercise. It is not a general-purpose query rewriting or separate query-reranking layer. The small course golden set measures retrieval, not production accuracy. LLM-as-judge results need careful interpretation.
