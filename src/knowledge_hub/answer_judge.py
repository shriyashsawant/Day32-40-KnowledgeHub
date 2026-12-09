# Parse the judge model's small JSON response.
import json
# Build a short, direct evaluation prompt.
from langchain_core.prompts import ChatPromptTemplate
# Use Gemini as a separate evaluator model.
from langchain_google_genai import ChatGoogleGenerativeAI
# Read the configured model name for grounded answers.
from knowledge_hub.settings import CHAT_MODEL

# Score whether an answer follows its evidence and answers its question.
def judge_answer(question: str, context: str, answer: str, model=None) -> dict:
    # Use a caller-provided model for demos or the configured Gemini model normally.
    evaluator = model or ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0)
    # Ask the judge for two simple scores and concise reasons in strict JSON.
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a careful RAG evaluator. Score faithfulness and answer relevance from 0 to 1. Faithfulness measures whether factual claims are supported by the supplied context. Relevance measures whether the answer addresses the question. Return JSON only with keys faithfulness, relevance, and note."),
        ("human", "Question: {question}\n\nContext: {context}\n\nAnswer: {answer}"),
    ])
    # Compose the prompt and evaluator into one small runnable.
    chain = prompt | evaluator
    # Ask for the two scores using the supplied question, evidence, and answer.
    result = chain.invoke({"question": question, "context": context, "answer": answer})
    # Read content from either a LangChain message or a simple test model.
    response_text = result.content if hasattr(result, "content") else result
    # Newer Gemini integrations can return text as a list of content blocks.
    if isinstance(response_text, list):
        # Collect text values while safely ignoring non-text blocks.
        response_text = "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in response_text
        )
    # Convert any remaining response type to plain text.
    response_text = str(response_text)
    # Remove surrounding whitespace from the judge response.
    cleaned_text = response_text.strip()
    # Find the JSON object if the model added a short preface or code fence.
    json_start = cleaned_text.find("{")
    # Find the end of the final JSON object in the response.
    json_end = cleaned_text.rfind("}")
    # Keep only the JSON object when both braces are present.
    if json_start >= 0 and json_end > json_start:
        cleaned_text = cleaned_text[json_start:json_end + 1]
    # Parse the JSON so invalid judge output is reported instead of mis-scored.
    scores = json.loads(cleaned_text)
    # Validate the two metric values before using them in a report.
    for metric in ("faithfulness", "relevance"):
        # Convert each score to a number for consistent output.
        scores[metric] = float(scores[metric])
        # Keep scores inside the documented zero-to-one range.
        if not 0.0 <= scores[metric] <= 1.0:
            raise ValueError(f"{metric} must be between 0 and 1")
    # Return the scores and the judge's short explanation.
    return scores

