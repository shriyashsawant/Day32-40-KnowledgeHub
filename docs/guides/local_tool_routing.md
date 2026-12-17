# How Gemini chooses a tool

A customer asks “What are my claims?” The app sends that sentence, previous messages, instructions and the available tools to Gemini. There is no list of recognized commands.

1. [Chat service](../../backend/src/knowledge_hub/chat/chat.py) reads the session, appends the question once and binds the tools to Gemini.
2. [Prompt](../../backend/src/knowledge_hub/chat/prompt.py) explains what to do with policy questions, factual lookups and missing information.
3. [Tools](../../backend/src/knowledge_hub/chat/tools.py) describe what each function does and its arguments. For example, Gemini can request `lookup_claims(list_all=True)`. Python supplies the customer scope separately.
4. [Graph](../../backend/src/knowledge_hub/chat/graph.py) checks for tool calls. If present, LangGraph runs them and sends the results back to Gemini. Otherwise the graph finishes.
5. [Source tracking](../../backend/src/knowledge_hub/sources.py) extracts record IDs and pages from tool results. [Chat history](../../backend/src/knowledge_hub/data/chat_history.py) stores the question, answer and citations.

A greeting can take one model call. A lookup typically takes two, one to select the tool and another to explain its result. More rounds are possible. Model choices can vary. Check the sources.

For policy wording the search tool calls [document search](../../backend/src/knowledge_hub/retrieve/search.py). For an estimate Python applies the [rate card](../../backend/src/knowledge_hub/claims/estimates.py). No chat tool registers a claim or records a review decision.
