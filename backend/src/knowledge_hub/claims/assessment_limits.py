"""Bound the wait for read-only work without blocking the human review."""

from concurrent.futures import Future
from threading import BoundedSemaphore, Thread

# A stuck read must not create unlimited background threads or delay shutdown.
_slots = BoundedSemaphore(12)


def run_with_deadline(agent, state, seconds):
    """Ignore late results. A running Python thread cannot be forcibly stopped."""
    if not _slots.acquire(blocking=False):
        raise TimeoutError("Specialist capacity exhausted")
    result = Future()

    def run():
        try:
            result.set_result(agent(state))
        except Exception as error:
            result.set_exception(error)
        finally:
            _slots.release()

    try:
        Thread(target=run, daemon=True).start()
    except RuntimeError:
        _slots.release()
        raise
    return result.result(timeout=seconds)
