"""Reusable function decorators."""

import logging
import time
from collections.abc import Callable
from functools import wraps


def log_input_output[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Log the call arguments, the return value and the execution time at DEBUG level."""
    log = logging.getLogger(func.__module__)

    @wraps(func)
    def wrap(*args: P.args, **kwargs: P.kwargs) -> R:
        log.debug("calling %s with args: %s, kwargs: %s", func.__name__, args, kwargs)
        start = time.perf_counter()
        result = func(*args, **kwargs)
        log.debug("%s returned: %r (took %.3fs)", func.__name__, result, time.perf_counter() - start)
        return result

    return wrap
