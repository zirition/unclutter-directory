from pathlib import Path

from ..commons import get_logger
from ..config.organize_config import OrganizeConfig
from ..entities.file import File
from ..execution.confirmation import ConfirmationHandler
from ..file_operations.file_matcher import FileMatcher
from .action_executor import ActionExecutor
from .unpacked_directory_cleaner import UnpackedDirectoryCleaner

logger = get_logger()


class FileProcessor:
    """
    Processes individual files according to matched rules.
    Coordinates between FileMatcher, ExecutionStrategy, and ActionExecutor.
    """

    def __init__(
        self,
        matcher: FileMatcher,
        confirmation_handler: ConfirmationHandler,
        config: OrganizeConfig,
    ):
        """
        Initialize file processor
        Args:
            matcher: FileMatcher instance for rule matching
            confirmation_handler: Handler for determining execution behavior
            config: OrganizeConfig instance
        """
        self.matcher = matcher
        self.confirmation_handler = confirmation_handler
        self.config = config
        self._cleaner = UnpackedDirectoryCleaner(config)

    def process_file(self, file_path: Path, target_dir: Path) -> bool:
        """
        Process a single file according to matching rules

        Args:
            file_path: Path to file to process
            target_dir: Base directory for relative path calculations

        Returns:
            True if the action ran or was planned in a dry run, False if skipped.
        """
        # Convert to File object for matching
        file_obj = File.from_path(file_path)

        # Find matching rule
        rule = self.matcher.match(file_obj)
        if not rule:
            return False

        # Extract action information
        action = rule.get("action", {})
        action_type = action.get("type")

        # Log the match (handler will log in dry-run/interactive modes)
        # Determine if we should execute the action using the confirmation handler
        context_info = str(file_path)
        cache_key = str(id(rule))

        if action_type == "delete":
            prompt_template = (
                "Do you want to delete {context}? [Y(es)/N(o)/A(ll)/Never]: "
            )
        else:
            # For non-delete actions, use an empty prompt (handler returns True automatically)
            prompt_template = ""

        should_execute = self.confirmation_handler.should_execute(
            context_info=context_info,
            prompt_template=prompt_template,
            cache_key=cache_key,
            action_type=action_type,
        )

        if not should_execute:
            return self.config.dry_run

        executor = ActionExecutor(action)
        final_path = executor.execute_action(
            file_path,
            target_dir,
            rule,
            self.config,
            cleaner=self._cleaner,
            raise_on_error=True,
        )
        return action_type == "delete" or final_path is not None

    def process_files(self, file_paths: list[Path], target_dir: Path) -> dict[str, int]:
        """
        Process multiple files and return statistics

        Args:
            file_paths: List of file paths to process
            target_dir: Base directory for relative path calculations

        Returns:
            Dictionary with processing statistics
        """
        stats = {
            "total_files": len(file_paths),
            "processed_files": 0,
            "skipped_files": 0,
            "errors": 0,
        }

        for file_path in file_paths:
            try:
                if self.process_file(file_path, target_dir):
                    stats["processed_files"] += 1
                else:
                    stats["skipped_files"] += 1
            except Exception as e:
                stats["errors"] += 1
                logger.error(f"❌ Error processing {file_path}: {e}")

        return stats
