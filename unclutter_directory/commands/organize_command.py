import sys

from ..commons import get_logger, setup_logging
from ..config.organize_config import OrganizeConfig
from ..execution.file_processor import FileProcessor
from ..factories.component_factory import ComponentFactory
from ..validation.validation_chain import ValidationChain

logger = get_logger()


class OrganizeCommand:
    """
    Main command orchestrator for the organize operation.
    Coordinates validation, component creation, and file processing.
    """

    def __init__(self, config: OrganizeConfig):
        """
        Initialize organize command

        Args:
            config: Configuration for the organize operation
        """
        self.config = config
        self.validation_chain = ValidationChain()
        self.factory = ComponentFactory()

    def execute(self) -> None:
        """
        Execute the organize operation following the complete workflow:
        1. Setup logging
        2. Validate configuration
        3. Process files
        """
        try:
            self._setup_logging()
            self._validate_config()
            self._process_files()
        except KeyboardInterrupt:
            logger.info("\nOperation cancelled by user")
        except Exception as e:
            logger.error(f"Unexpected error during organize operation: {e}")
            raise

    def _setup_logging(self) -> None:
        """Configure logging based on configuration"""
        setup_logging(self.config.quiet)

    def _validate_config(self) -> None:
        """Validate configuration and exit if invalid"""
        errors = self.validation_chain.validate(self.config)
        if errors:
            logger.error("Configuration validation failed:")
            for error in errors:
                logger.error(f"  • {error}")
            sys.exit(1)

    def _process_files(self) -> None:
        """Process all files in target directory"""
        try:
            # Create components using factory
            collector = self.factory.create_file_collector(self.config)
            matcher = self.factory.create_file_matcher(self.config)
            confirmation_handler = self.factory.create_confirmation_handler(self.config)

            # Collect files to process
            files = collector.collect(self.config.target_dir)

            # Filter out the rules file, even when its configured path is relative.
            rules_file_path = self.config.rules_file_path
            protected_file_identity = None
            protected_directory_identities = set()
            if rules_file_path is not None:
                try:
                    rules_stat = rules_file_path.stat()
                    protected_file_identity = (rules_stat.st_dev, rules_stat.st_ino)
                except OSError:
                    pass
                for parent in rules_file_path.parents:
                    try:
                        parent_stat = parent.stat()
                        protected_directory_identities.add(
                            (parent_stat.st_dev, parent_stat.st_ino)
                        )
                    except OSError:
                        continue

            filtered_files = []
            for file_path in files:
                if rules_file_path is None:
                    filtered_files.append(file_path)
                    continue
                if file_path == rules_file_path:
                    continue

                try:
                    file_stat = file_path.stat()
                    file_identity = (file_stat.st_dev, file_stat.st_ino)
                except OSError:
                    filtered_files.append(file_path)
                    continue

                if file_identity == protected_file_identity:
                    continue

                if (
                    file_path.is_dir()
                    and file_identity in protected_directory_identities
                ):
                    continue

                filtered_files.append(file_path)
            files = filtered_files

            if not files:
                logger.info("No files found to process")
                return

            # Process files
            processor = FileProcessor(matcher, confirmation_handler, self.config)
            stats = processor.process_files(files, self.config.target_dir)

            # Log summary statistics
            self._log_processing_summary(stats)

        except Exception as e:
            logger.error(f"Error during file processing: {e}")
            raise

    def _log_processing_summary(self, stats: dict[str, int]) -> None:
        """Log processing summary statistics"""
        total = stats["total_files"]
        processed = stats["processed_files"]
        skipped = stats["skipped_files"]
        errors = stats["errors"]

        if self.config.dry_run:
            logger.info(
                f"Dry run completed: {processed}/{total} files would be processed"
            )
        else:
            logger.info(f"Processing completed: {processed}/{total} files processed")

        if skipped > 0:
            logger.info(f"  • {skipped} files skipped (no matching rules)")
        if errors > 0:
            logger.warning(f"  • {errors} files had errors during processing")
