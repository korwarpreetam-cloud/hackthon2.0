import time
import logging
from typing import Callable, TypeVar, Any
from backend.app.extraction.exceptions import LLMTimeoutError, LLMRateLimitError, LLMProviderError

logger = logging.getLogger("ai.retry")

T = TypeVar("T")


def execute_with_retry(
    operation: Callable[[], T],
    max_retries: int = 3,
    initial_delay: float = 0.5,
    backoff_factor: float = 2.0,
    retryable_exceptions: tuple = (LLMTimeoutError, LLMRateLimitError, ConnectionError),
) -> T:
    """
    Executes a callable with exponential backoff and jitter.
    """
    delay = initial_delay
    last_exception = None

    for attempt in range(1, max_retries + 1):
        try:
            return operation()
        except retryable_exceptions as e:
            last_exception = e
            logger.warning(
                f"LLM operation failed on attempt {attempt}/{max_retries}: {str(e)}. Retrying in {delay:.2f}s..."
            )
            if attempt == max_retries:
                break
            time.sleep(delay)
            delay *= backoff_factor
        except Exception as e:
            logger.error(f"Non-retryable error in LLM operation: {str(e)}")
            raise

    raise LLMProviderError(f"Operation failed after {max_retries} attempts: {str(last_exception)}")
