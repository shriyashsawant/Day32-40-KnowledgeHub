"""Timeouts, retries and retrieval fallback messages."""

import asyncio
from typing import Any, Awaitable, Callable


class TransientServiceError(Exception):
    """A temporary upstream failure such as rate limiting or service outage."""


# Decide whether a raised error looks transient and may be retried.
def is_transient_error(error: Exception) -> bool:
    # Timeouts are safe to retry because they do not imply a business result.
    if isinstance(error, (TimeoutError, asyncio.TimeoutError, TransientServiceError)):
        return True
    # Retry only explicit HTTP rate-limit and server-error status codes.
    status = getattr(error, "status_code", None)
    return status == 429 or isinstance(status, int) and 500 <= status <= 599


# Run an async operation with a timeout and at most two transient retries.
async def run_with_retry(
    operation: Callable[[], Awaitable[Any]],
    timeout_seconds: float = 10.0,
    max_retries: int = 2,
    base_delay: float = 0.1,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
) -> Any:
    # Reject unsafe policy values instead of silently allowing unlimited work.
    if timeout_seconds <= 0 or not 0 <= max_retries <= 2 or base_delay < 0:
        raise ValueError("timeout must be positive, retries 0–2, and delay non-negative")
    # Track retry attempts independently of business call results.
    attempt = 0
    while True:
        try:
            # Bound each network or database operation by an explicit timeout.
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except Exception as error:
            # Return validation, not-found, permission, and deterministic errors immediately.
            if not is_transient_error(error) or attempt >= max_retries:
                raise
            # Use exponential backoff capped at one second for a short demo.
            await sleep(min(base_delay * (2**attempt), 1.0))
            # Count only retries, so max_retries means retries after the first try.
            attempt += 1


# Execute a sync or async call with a deadline, without claiming a retry occurred.
async def run_with_timeout(
    operation: Callable[[], Awaitable[Any]], timeout_seconds: float = 10.0
) -> Any:
    # Reject zero and negative timeouts before invoking the operation.
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    # Use asyncio's timeout primitive to cancel a slow async operation.
    return await asyncio.wait_for(operation(), timeout=timeout_seconds)


def citation_fallback(citations: list[dict[str, Any]], error: Exception | None = None) -> dict[str, Any]:
    # Keep the message explicit and never imply that text generation succeeded.
    answer = "Answer generation is unavailable. Review the retrieved evidence below."
    # Return the provided citations unchanged so provenance remains inspectable.
    return {
        "answer": answer,
        "citations": citations,
        "generation_available": False,
        "error_code": "GENERATION_UNAVAILABLE",
    }
