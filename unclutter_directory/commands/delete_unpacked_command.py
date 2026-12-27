"""
Delete Unpacked Command - Removes uncompressed directories that match compressed files.
"""

import shutil

from ..commons import get_logger, setup_logging
from ..comparison import ArchiveDirectoryComparator, ComparisonResult
from ..config.delete_unpacked_config import DeleteUnpackedConfig
from ..execution.confirmation import ConfirmationHandler
from ..factories.component_factory import ComponentFactory

logger = get_logger()


class DeleteUnpackedCommand:
    """Command for checking and removing duplicate directories that match compressed files."""

    def __init__(self, config: DeleteUnpackedConfig):
        self.config = config
        self.comparator = ArchiveDirectoryComparator(
            include_hidden=config.include_hidden
        )
        self.confirmation_handler: ConfirmationHandler = (
            ComponentFactory.create_confirmation_handler(config)
        )

    def execute(self) -> int:
        """
        Execute the check duplicates operation.
        Finds archive-directory pairs and compares them, potentially deleting duplicates.
        """
        try:
            setup_logging(self.config.quiet)
            logger.info(
                f"🔍 Scanning for uncompressed directories in {self.config.target_dir}"
            )

            potential_pairs = self.comparator.find_potential_duplicates(
                self.config.target_dir
            )

            if not potential_pairs:
                logger.info("✅ No potential archive-directory duplicates found")
                return 0

            logger.info(
                f"📦 Found {len(potential_pairs)} potential duplicates to check"
            )

            all_results = []
            deleted_count = 0
            had_errors = False

            for archive_path, directory_path in potential_pairs:
                logger.info(f"Comparing: {archive_path.name} ↔ {directory_path.name}")

                try:
                    result = self.comparator.compare_archive_and_directory(
                        archive_path, directory_path
                    )
                except Exception as e:
                    had_errors = True
                    logger.error(
                        f"❌ Error comparing {archive_path.name} with {directory_path.name}: {e}"
                    )
                    continue

                all_results.append(result)

                if result.identical:
                    logger.info("✅ Structures are identical")

                    context_info = f"directory '{directory_path.name}' (identical to '{archive_path.name}')"
                    prompt_template = "Delete duplicate directory '{context}'? [Y(es)/N(o)/A(ll)/Never]: "
                    cache_key = str(directory_path.parent)

                    if self.confirmation_handler.should_execute(
                        context_info=context_info,
                        prompt_template=prompt_template,
                        cache_key=cache_key,
                        action_type="delete",
                    ):
                        try:
                            if not self.comparator.recheck_before_deletion(
                                archive_path, directory_path
                            ):
                                continue
                            shutil.rmtree(directory_path)
                            deleted_count += 1
                        except Exception as e:
                            had_errors = True
                            logger.error(
                                f"❌ Error deleting {directory_path.name}: {e}"
                            )
                    else:
                        logger.info(f"⏭️  Skipping deletion of {directory_path.name}")
                else:
                    logger.info("❌ Structures differ:")
                    for diff in result.differences[:5]:
                        logger.info(f"   • {diff}")
                    if len(result.differences) > 5:
                        logger.info(
                            f"   • ... and {len(result.differences) - 5} more differences"
                        )

            self._print_summary(all_results, deleted_count, len(potential_pairs))
            return 1 if had_errors else 0

        except KeyboardInterrupt:
            logger.info("\n⏹️  Operation cancelled by user")
            return 130

    def _print_summary(
        self, results: list[ComparisonResult], deleted_count: int, total_pairs: int
    ) -> None:
        """Print a summary of the operation."""
        summary = self.comparator.get_comparison_summary(results)

        logger.info("\n📊 Summary:")
        logger.info(f"   • Total pairs checked: {total_pairs}")
        logger.info(
            f"   • Identical structures: {summary['identical']} ({summary['identical_percentage']:.1f}%)"
        )
        logger.info(f"   • Different structures: {summary['different']}")
        logger.info(f"   • Directories deleted: {deleted_count}")
