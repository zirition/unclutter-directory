import pytest

from unclutter_directory.commons.logging import get_logger


@pytest.fixture(autouse=True)
def _reset_unclutter_logger():
    """Prevent setup_logging() calls in one test from leaking logger state to later tests."""
    log = get_logger()
    original_level = log.level
    original_handlers = list(log.handlers)
    try:
        yield
    finally:
        log.setLevel(original_level)
        log.handlers[:] = original_handlers
