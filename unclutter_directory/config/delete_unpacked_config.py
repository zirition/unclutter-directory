from dataclasses import dataclass
from pathlib import Path

from ..config.organize_config import ExecutionMode


@dataclass
class DeleteUnpackedConfig:
    """Configuration for the delete-unpacked operation."""

    target_dir: Path
    always_delete: bool = False
    never_delete: bool = False
    include_hidden: bool = False
    quiet: bool = False

    def __post_init__(self):
        """Validate configuration after initialization"""
        errors = []

        if not self.target_dir.exists():
            errors.append(f"Target directory does not exist: {self.target_dir}")
        elif not self.target_dir.is_dir():
            errors.append(f"Target path is not a directory: {self.target_dir}")

        if self.always_delete and self.never_delete:
            errors.append("Cannot specify both --always-delete and --never-delete")

        if errors:
            raise ValueError("Invalid configuration: " + "; ".join(errors))

    @property
    def execution_mode(self) -> ExecutionMode:
        """Determine execution mode based on configuration flags."""
        if self.never_delete:
            return ExecutionMode.DRY_RUN
        elif self.always_delete:
            return ExecutionMode.AUTOMATIC
        else:
            return ExecutionMode.INTERACTIVE
