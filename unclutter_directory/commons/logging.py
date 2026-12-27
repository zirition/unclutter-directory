import logging
import sys

logger = logging.getLogger("unclutter_directory")


def setup_logging(quiet: bool = False):
    """
    Configure global logging based on quiet flag.

    Args:
        quiet: If True, set level to ERROR; otherwise INFO
    """
    level = logging.ERROR if quiet else logging.INFO
    formatter = logging.Formatter("%(message)s")

    # Remove previously attached unclutter handlers without disturbing
    # root logger handlers (e.g. pytest's caplog handler).
    for existing in list(logger.handlers):
        if getattr(existing, "_unclutter_handler", False):
            logger.removeHandler(existing)

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(level)
    stdout_handler.setFormatter(formatter)
    stdout_handler.addFilter(lambda record: record.levelno < logging.ERROR)
    stdout_handler._unclutter_handler = True

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.ERROR)
    stderr_handler.setFormatter(formatter)
    stderr_handler._unclutter_handler = True

    logger.addHandler(stdout_handler)
    logger.addHandler(stderr_handler)
    logger.setLevel(logging.DEBUG)


def get_logger():
    return logger
