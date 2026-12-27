"""Clean unpacked directories that match processed archives."""

import shutil
from pathlib import Path

from ..commons import get_logger
from ..comparison import ArchiveDirectoryComparator
from ..config.organize_config import OrganizeConfig, rules_parent_identities
from .confirmation import ConfirmationHandler

logger = get_logger()


class UnpackedDirectoryCleaner:
    """Compare and delete unpacked directories identical to archives."""

    def __init__(self, config: OrganizeConfig):
        self.config = config
        self.deleted_directories: set[Path] = set()
        self.comparator = ArchiveDirectoryComparator(
            include_hidden=config.include_hidden
        )
        self._confirmation_handler: ConfirmationHandler | None = None

    def clean(self, original_archive_path: Path, final_archive_path: Path) -> None:
        """Clean the unpacked directory if it is identical to the final archive."""
        logger.info(
            f"Checking for unpacked directory to clean for archive: {final_archive_path}"
        )
        expected_dir_path = original_archive_path.with_name(
            self.comparator.get_expected_dir_name(original_archive_path)
        )

        if not expected_dir_path.exists():
            logger.debug(f"Unpacked directory not found: {expected_dir_path}")
            return

        if not expected_dir_path.is_dir():
            logger.warning(
                f"Expected path exists but is not a directory: {expected_dir_path}"
            )
            return

        rules_path = self.config.rules_file_path
        if rules_path is not None:
            info = expected_dir_path.stat()
            if (info.st_dev, info.st_ino) in rules_parent_identities(rules_path):
                logger.info(
                    f"Skipping deletion of {expected_dir_path}: contains active rules"
                )
                return

        logger.info(
            f"Comparing archive {final_archive_path} with directory {expected_dir_path}"
        )
        result = self.comparator.compare_archive_and_directory(
            final_archive_path, expected_dir_path
        )

        if not result.identical:
            logger.info(
                f"Archive and directory are not identical. Differences: {result.differences}"
            )
            return

        logger.info(
            "Archive and directory are identical. Checking deletion strategy..."
        )

        if self._confirmation_handler is None:
            from ..factories.component_factory import ComponentFactory

            self._confirmation_handler = ComponentFactory.create_confirmation_handler(
                self.config
            )

        context_info = f"directory '{expected_dir_path.name}' (identical to '{final_archive_path.name}')"
        prompt_template = (
            "Delete duplicate directory '{context}'? [Y(es)/N(o)/A(ll)/Never]: "
        )
        cache_key = str(expected_dir_path.parent)

        if self._confirmation_handler.should_execute(
            context_info=context_info,
            prompt_template=prompt_template,
            cache_key=cache_key,
            action_type="delete",
        ):
            if not self.comparator.recheck_before_deletion(
                final_archive_path, expected_dir_path
            ):
                return
            logger.info(f"Proceeding with deletion of {expected_dir_path}")
            shutil.rmtree(expected_dir_path)
            self.deleted_directories.add(expected_dir_path)
            logger.info(f"✅ Deleted duplicate directory: {expected_dir_path}")
        else:
            logger.info(f"Deletion skipped for {expected_dir_path}")
