"""Confirmation handlers for execution decisions."""

from abc import ABC, abstractmethod

from ..commons import get_logger

logger = get_logger()


class ConfirmationHandler(ABC):
    """Abstract base class for action confirmation handlers."""

    @abstractmethod
    def should_execute(
        self,
        context_info: str,
        prompt_template: str,
        cache_key: str | None = None,
        action_type: str | None = None,
    ) -> bool:
        """Return whether an action should proceed."""
        pass


class DryRunConfirmationHandler(ConfirmationHandler):
    """Handler for dry-run mode that logs actions without executing them."""

    def should_execute(
        self,
        context_info: str,
        prompt_template: str,
        cache_key: str | None = None,
        action_type: str | None = None,
    ) -> bool:
        action_desc = action_type if action_type else "execute action"
        logger.info(f"[DRY RUN] Would {action_desc} for {context_info}")
        return False


class AutomaticConfirmationHandler(ConfirmationHandler):
    """Handler for automatic execution without user interaction."""

    def __init__(self, always_confirm: bool = False):
        self.always_confirm = always_confirm

    def should_execute(
        self,
        context_info: str,
        prompt_template: str,
        cache_key: str | None = None,
        action_type: str | None = None,
    ) -> bool:
        if action_type is not None and action_type != "delete":
            return True

        if not self.always_confirm:
            logger.info(f"Skipping delete action for {context_info} (automatic mode)")
        return self.always_confirm


class InteractiveConfirmationHandler(ConfirmationHandler):
    """Handler for interactive execution with response caching."""

    def __init__(self):
        self._responses: dict[str, str] = {}

    def should_execute(
        self,
        context_info: str,
        prompt_template: str,
        cache_key: str | None = None,
        action_type: str | None = None,
    ) -> bool:
        if action_type is not None and action_type != "delete":
            return True

        if cache_key and cache_key in self._responses:
            return self._responses[cache_key] == "a"

        prompt = prompt_template.format(context=context_info)
        valid_responses = {"y", "n", "a", "never"}
        default_response = "y"

        while True:
            try:
                response = input(prompt).strip().lower() or default_response
                if response in valid_responses:
                    break
                print("Invalid response. Please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nOperation cancelled by user.")
                raise

        if response in ("a", "never") and cache_key:
            self._responses[cache_key] = response

        return response in ("y", "a")
