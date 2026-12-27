from ..config.delete_unpacked_config import DeleteUnpackedConfig
from ..config.organize_config import ExecutionMode, OrganizeConfig
from ..execution.confirmation import (
    AutomaticConfirmationHandler,
    ConfirmationHandler,
    DryRunConfirmationHandler,
    InteractiveConfirmationHandler,
)
from ..file_operations.file_collector import FileCollector
from ..file_operations.file_matcher import FileMatcher


class ComponentFactory:
    """
    Factory for creating configured components.
    Centralizes object creation and configuration logic.
    """

    @staticmethod
    def create_file_matcher(config: OrganizeConfig) -> FileMatcher:
        """Use exactly the rules checked by RulesFileValidator."""
        if config.validated_rules is None:
            raise RuntimeError("Rules must be validated before processing")
        return FileMatcher(config.validated_rules)

    @staticmethod
    def create_file_collector(config: OrganizeConfig) -> FileCollector:
        """
        Create configured FileCollector

        Args:
            config: Configuration containing collection preferences

        Returns:
            Configured FileCollector instance
        """
        return FileCollector(include_hidden=config.include_hidden)

    @staticmethod
    def create_confirmation_handler(
        config: OrganizeConfig | DeleteUnpackedConfig,
    ) -> ConfirmationHandler:
        """
        Create appropriate confirmation handler based on configuration.
        Works with both OrganizeConfig and DeleteUnpackedConfig.

        Args:
            config: Configuration determining handler type (OrganizeConfig or DeleteUnpackedConfig)

        Returns:
            Appropriate ConfirmationHandler instance
        """
        if config.execution_mode == ExecutionMode.DRY_RUN:
            return DryRunConfirmationHandler()
        elif config.execution_mode == ExecutionMode.AUTOMATIC:
            return AutomaticConfirmationHandler(always_confirm=config.always_delete)
        elif config.execution_mode == ExecutionMode.INTERACTIVE:
            return InteractiveConfirmationHandler()
