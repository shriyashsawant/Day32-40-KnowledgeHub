from concurrent.futures import Future
from threading import BoundedSemaphore, Thread

_slots = BoundedSemaphore(12)


def run_with_deadline(agent, state, seconds):
    """Ignore late results. A running Python thread cannot be forcibly stopped."""
    if not _slots.acquire(blocking=False):
        raise TimeoutError("Specialist capacity exhausted")
    result = Future()

    def run():
        """Release the specialist slot when the background task finishes."""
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
