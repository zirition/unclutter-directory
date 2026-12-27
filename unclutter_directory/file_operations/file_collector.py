from pathlib import Path

from ..commons import get_logger

logger = get_logger()


class FileCollector:
    """Collect files from directories with optional hidden-file filtering."""

    def __init__(self, include_hidden: bool = False):
        self.include_hidden = include_hidden

    def collect(self, target_dir: Path) -> list[Path]:
        """Collect items from target_dir, optionally skipping hidden entries."""
        try:
            all_items = list(target_dir.iterdir())
        except PermissionError as e:
            logger.error(f"Permission denied accessing directory: {target_dir}")
            raise e
        except Exception as e:
            logger.error(f"Error accessing directory {target_dir}: {e}")
            raise e

        filtered_items = []

        for item in all_items:
            if not self.include_hidden and item.name.startswith("."):
                logger.debug(f"Skipping hidden item: {item}")
                continue

            filtered_items.append(item)

        logger.debug(f"Collected {len(filtered_items)} items from {target_dir}")
        return filtered_items
