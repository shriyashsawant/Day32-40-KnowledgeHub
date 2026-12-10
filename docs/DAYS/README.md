# Days 32–40: Beginner's guide

This folder explains each project increment in plain language: what was built, why it was built, where its code lives, how to run it, and what the result tells you.

## Which requirements were checked

On 9 December 2026, Chrome opened the Learnlytica “Incremental Project Lab” in the GenAI and MLOPs course. Day 32's course panel showed 21 of 27 items done; its assessment showed 87% passed. The Day 36 panel showed LangGraph lessons on reducers/checkpoints, a ReAct tool loop, ToolNode dispatch, and bounded planning. Its embedded project panel unexpectedly displayed a RetailMind Day 22 assignment, even though the selected course day was Day 36. This is a portal content mismatch, so that embedded assignment was not treated as Day 36's requirements. The Learnlytica labs for Days 32–37 were inspected earlier in this project history. Days 38–40 in this repository are the continuation requested by the user and use the Pavan KnowledgeHub guide plus the integrated Day 40 release flow; this session did not find portal requirements for 38–40.

The project uses one small KnowledgeHub folder throughout. Earlier lessons focus on the course's teaching topics. The later claims example uses the included cleaned synthetic dataset. There is no real customer data.

## Start here

```text
Documents → small pieces → search → evidence-based answer → tools → workflow → review
```

```mermaid
flowchart LR
    D32[32: Read and store documents] --> D33[33: Search and answer with sources]
    D33 --> D34[34: Add filters, short chat history, and sample graph]
    D34 --> D35[35: Add typed business tools]
    D35 --> D36[36: Add state, tool loop, bounded plan]
    D36 --> D37[37: Coordinate three simple workers]
    D37 --> D38[38: Route local tools through LangGraph]
    D38 --> D39[39: Handle common failures and save review decisions]
    D39 --> D40[40: Show claim report and human review in a small web page]
```

## Day pages

- [Day 32 — Load and store documents](DAY_32.md)
- [Day 33 — Search and answer with evidence](DAY_33.md)
- [Day 34 — Filter, follow up, and look up relationships](DAY_34.md)
- [Day 35 — Let the model call safe tools](DAY_35.md)
- [Day 36 — State, tools, and a limited plan](DAY_36.md)
- [Day 37 — Coordinate three small workers](DAY_37.md)
- [Day 38 — Local tool routing in LangGraph](DAY_38.md)
- [Day 39 — Make calls safer and keep a review log](DAY_39.md)
- [Day 40 — Run the whole claim and review demo](DAY_40.md)

## The simplest way to see the whole project

Install dependencies once with `python3.13 -m pip install --user --break-system-packages -e .`. Run `python3.13 -m scripts.day40_release_demo` for the command-line flow, or `python3.13 -m uvicorn knowledge_hub.day40_api:app --host 127.0.0.1 --port 8000` and open `http://127.0.0.1:8000` for the simple browser UI. The browser page is served by the same app and uses no JavaScript framework or separate frontend build.

## Things this project intentionally keeps small

The browser UI has three parts: start a claim, inspect its report, and save a human decision. The example uses synthetic documents and simple local rules. The Day 34 chat history is short-lived, and Day 36/40 graph checkpoints are held in memory. The review audit is local SQLite. The API has no login and is only for local learning. See [ADVANCED_TOPICS.md](../ADVANCED_TOPICS.md) for items outside this beginner implementation.
