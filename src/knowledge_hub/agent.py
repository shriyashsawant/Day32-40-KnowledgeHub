# Import JSON for readable tool-call traces and tool responses.
import json
# Import message classes used to talk to Gemini with tool results.
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
# Import Gemini's LangChain chat model.
from langchain_google_genai import ChatGoogleGenerativeAI
# Import configured model settings for the live tool-calling example.
from knowledge_hub.settings import CHAT_MODEL
# Import the typed business and KnowledgeHub tool definitions.
from knowledge_hub.business_tools import build_tools

# Read text from either plain strings or Gemini's newer list of text blocks.
def _message_text(content) -> str:
    # Return ordinary text without additional conversion.
    if isinstance(content, str):
        return content
    # Join text blocks and ignore other structured response parts.
    if isinstance(content, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    # Convert an unusual but printable model response to text.
    return str(content)

# Validate and execute one tool request using only registered application functions.
def execute_tool_call(tool_name: str, tool_args: dict, tools_by_name: dict) -> tuple[object, list[dict]]:
    # Begin a visible trace with the model's requested name and arguments.
    trace = [{"event": "model_tool_call", "tool": tool_name, "arguments": tool_args}]
    # Look up the function only in the application's allowlisted tool map.
    selected_tool = tools_by_name.get(tool_name)
    # Return a controlled error when the model asks for an unavailable tool.
    if selected_tool is None:
        result = {"error": f"Tool '{tool_name}' is not available."}
        trace.append({"event": "tool_result", "tool": tool_name, "result": result})
        return result, trace
    # Record application execution separately from model intent.
    trace.append({"event": "application_execution", "tool": tool_name})
    # Validate and execute the selected function using its Pydantic schema.
    try:
        # StructuredTool checks required fields and types before calling Python.
        result = selected_tool.invoke(tool_args)
    # Convert invalid arguments into a safe structured tool result.
    except Exception as error:
        result = {"error": f"Invalid arguments for {tool_name}: {error}"}
    # Record the result that the application produced.
    trace.append({"event": "tool_result", "tool": tool_name, "result": result})
    # Return the structured result and all application-side trace rows.
    return result, trace

# Run a bounded model-tool-model loop and record every application-side action.
def run_tool_assistant(question: str, model=None, tools=None, max_steps: int = 3) -> dict:
    # Reject an empty question before calling the model.
    if not question.strip():
        raise ValueError("question cannot be empty")
    # Reject a missing or unbounded step budget early.
    if max_steps < 1 or max_steps > 10:
        raise ValueError("max_steps must be between 1 and 10")
    # Use injected tools in tests or build the documented tool set for normal use.
    available_tools = tools or build_tools()
    # Build a name-to-function map so only application-approved tools execute.
    tools_by_name = {tool.name: tool for tool in available_tools}
    # Create the Gemini chat model only when a test model was not supplied.
    chat_model = model or ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0, timeout=10, max_retries=2)
    # Let Gemini choose from only the explicitly registered functions.
    model_with_tools = chat_model.bind_tools(available_tools)
    # Keep one short instruction that distinguishes model decisions from execution.
    messages = [SystemMessage(content="You are a helpful KnowledgeHub assistant. Use knowledge_search for document questions, coverage_check for claim eligibility, policy_lookup for policy details, and calculate for arithmetic. When knowledge_search is used, cite its source path. Do not invent tool results. If no tool is needed, answer directly. The application executes every proposed tool call."), HumanMessage(content=question)]
    # Keep a chronological record of model decisions and app-side tool work.
    trace = []
    # Ask the model and execute its tool calls for at most the configured steps.
    for step in range(1, max_steps + 1):
        # Ask Gemini to answer or propose one or more registered tool calls.
        response = model_with_tools.invoke(messages)
        # Keep the model's response so its tool request stays in conversation context.
        messages.append(response)
        # Read normalized function calls from the LangChain AI message.
        tool_calls = getattr(response, "tool_calls", []) or []
        # Return immediately when Gemini answered without requesting a tool.
        if not tool_calls:
            return {"question": question, "answer": _message_text(response.content), "trace": trace, "steps": step}
        # Execute each requested tool in application code, never by model-generated code.
        for call in tool_calls:
            # Read the requested function name and its structured arguments.
            tool_name = call.get("name", "")
            # Read the arguments without modifying the model's request.
            tool_args = call.get("args", {})
            # Validate and execute only the requested registered application function.
            tool_result, tool_trace = execute_tool_call(tool_name, tool_args, tools_by_name)
            # Add the model step number to every detailed tool trace row.
            trace.extend({"step": step, **event} for event in tool_trace)
            # Serialize the tool result for Gemini and for the trace report.
            result_text = json.dumps(tool_result, default=str)
            # Send the result back as a tool message linked to this exact call.
            messages.append(ToolMessage(content=result_text, tool_call_id=call.get("id", f"{step}-{tool_name}")))
    # Stop after the configured number of model calls and return the visible trace.
    return {"question": question, "answer": f"Stopped after the {max_steps}-step limit; see the trace for completed tool calls.", "trace": trace, "steps": max_steps, "stopped_by_step_limit": True}
