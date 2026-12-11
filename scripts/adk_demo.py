"""Run the small ADK proof of concept for one fictional sample claim."""

# Import asyncio for ADK's asynchronous runner lifecycle.
import asyncio
# Import standard environment access for the API key presence check.
import os
# Import the ADK development runner for a local, in-memory session.
from google.adk.runners import InMemoryRunner
# Import the structured user-message types used by the current ADK runner API.
from google.genai import types
# Import this lesson's limited two-tool agent.
from knowledge_hub.adk_agent import root_agent


# Create an ADK session, invoke one request, and print only final text events.
async def main() -> None:
    # Require an API key before making a live model request.
    if not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError("Set GOOGLE_API_KEY in .env before running the ADK demo.")
    # Use ADK's temporary local runner, suitable for a small comparison demo.
    runner = InMemoryRunner(agent=root_agent, app_name="knowledgehub_claims_adk")
    # Start one fresh in-memory session for the sample user.
    session = await runner.session_service.create_session(app_name=runner.app_name, user_id="knowledgehub_demo", session_id="claim_context_demo")
    # Build the short claim request as a standard user message.
    message = types.Content(role="user", parts=[types.Part.from_text(text="Summarize claim CLM-1004. Use both available tools, cite the claim ID and the document IDs/sections returned by evidence search. Do not decide coverage.")])
    # Stream ADK events and print user-visible text only.
    async for event in runner.run_async(user_id="knowledgehub_demo", session_id=session.id, new_message=message):
        # Skip intermediate tool payloads and emit plain response text.
        if event.is_final_response() and event.content and event.content.parts:
            # Print each final text part from ADK's response.
            for part in event.content.parts:
                if part.text:
                    print(part.text)


# Run the proof-of-concept from the project root with Python.
if __name__ == "__main__":
    # Start the asynchronous demo and close the runner at process exit.
    asyncio.run(main())
