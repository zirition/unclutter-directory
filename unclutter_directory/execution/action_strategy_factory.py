"""Factory for action strategies."""

from ..commons import get_logger
from .action_strategies import (
    ActionStrategy,
    CompressStrategy,
    DeleteStrategy,
    MoveStrategy,
)


class ActionStrategyFactory:
    """Create and manage action strategy instances."""

    _strategies: dict[str, type[ActionStrategy]] = {
        "move": MoveStrategy,
        "delete": DeleteStrategy,
        "compress": CompressStrategy,
    }

    @classmethod
    def create_strategy(
        cls, action_type: str, logger_instance=None
    ) -> ActionStrategy | None:
        """Create a strategy instance for the specified action type."""
        if logger_instance is None:
            logger_instance = get_logger()

        strategy_class = cls._strategies.get(action_type)
        if not strategy_class:
            return None

        return strategy_class(logger_instance)

    @classmethod
    def get_available_actions(cls) -> list[str]:
        """Return all registered action types."""
        return list(cls._strategies.keys())

    @classmethod
    def is_action_supported(cls, action_type: str) -> bool:
        """Return whether the action type is registered."""
        return action_type in cls._strategies

    @classmethod
    def register_strategy(
        cls, action_type: str, strategy_class: type[ActionStrategy]
    ) -> None:
        """Register a strategy class for an action type."""
        if action_type in cls._strategies:
            raise ValueError(f"Action type '{action_type}' is already registered")

        if not isinstance(strategy_class, type) or not issubclass(
            strategy_class, ActionStrategy
        ):
            raise ValueError("strategy_class must be a subclass of ActionStrategy")

        cls._strategies[action_type] = strategy_class

    @classmethod
    def unregister_strategy(cls, action_type: str) -> bool:
        """Remove a strategy registration, returning whether it existed."""
        if action_type in cls._strategies:
            del cls._strategies[action_type]
            return True
        return False

    @classmethod
    def get_strategy_class(cls, action_type: str) -> type[ActionStrategy] | None:
        """Return the registered strategy class for an action type."""
        return cls._strategies.get(action_type)

    @classmethod
    def get_strategy_info(cls) -> dict[str, str]:
        """Return a mapping of action types to strategy class names."""
        return {
            action_type: strategy_class.__name__
            for action_type, strategy_class in cls._strategies.items()
        }
