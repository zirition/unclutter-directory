"""Execute file organization actions."""

from pathlib import Path

from unclutter_directory.commons import get_logger, validations

from ..commons.aliases import Rule
from ..config.organize_config import OrganizeConfig
from ..entities.compressed_archive import get_archive_manager
from ..entities.file import File
from .action_strategy_factory import ActionStrategyFactory
from .unpacked_directory_cleaner import UnpackedDirectoryCleaner

logger = get_logger()


class ActionExecutor:
    """Execute configured actions using strategies."""

    def __init__(
        self, action: dict, strategy_factory: ActionStrategyFactory | None = None
    ):
        self.action = action
        self.strategy_factory = strategy_factory or ActionStrategyFactory()

    @property
    def supported_actions(self) -> list[str]:
        """Return supported action types."""
        return self.strategy_factory.get_available_actions()

    def execute_action(
        self,
        file_path: Path,
        parent_path: Path,
        rule: Rule,
        config: OrganizeConfig,
        *,
        cleaner: UnpackedDirectoryCleaner | None = None,
        raise_on_error: bool = False,
    ) -> Path | None:
        """Execute the configured action on a file with validation and error handling."""
        action_type = self.action.get("type")
        target = self.action.get("target", "")

        if (
            not isinstance(action_type, str)
            or action_type not in validations.VALID_ACTIONS
        ):
            message = f"Invalid action type for file {file_path}"
            if raise_on_error:
                raise ValueError(message)
            logger.warning(message)
            return None
        if action_type in ["move", "compress"] and not target:
            message = f"Missing target for {action_type} action on {file_path}"
            if raise_on_error:
                raise ValueError(message)
            logger.warning(message)
            return None

        strategy = self.strategy_factory.create_strategy(action_type, logger)
        if not strategy:
            message = f"Unsupported action type '{action_type}' for file {file_path}"
            if raise_on_error:
                raise ValueError(message)
            logger.warning(message)
            return None

        should_clean = rule.get("delete_unpacked_on_match", False)
        manager = get_archive_manager(File.from_path(file_path))
        is_preexisting_archive = not file_path.is_dir() and manager is not None

        try:
            final_path = strategy.execute(file_path, parent_path, target)
            if should_clean and is_preexisting_archive and final_path is not None:
                try:
                    logger.info(
                        f"Cleaning unpacked directory for preexisting archive {file_path}"
                    )
                    if cleaner is None:
                        cleaner = UnpackedDirectoryCleaner(config)
                    cleaner.clean(file_path, final_path)
                except Exception as clean_e:
                    logger.error(
                        f"Error during unpacked directory cleanup for {file_path}: {clean_e}"
                    )
            return final_path
        except Exception as e:
            if raise_on_error:
                raise
            logger.error(f"❌ Unexpected error processing {file_path}: {e}")
            return None
