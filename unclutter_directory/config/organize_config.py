from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from ..commons.aliases import Rules


class ExecutionMode(Enum):
    """Execution mode for organize operation"""

    DRY_RUN = "dry_run"
    INTERACTIVE = "interactive"
    AUTOMATIC = "automatic"


@dataclass
class OrganizeConfig:
    """Configuration object for organize operation"""

    target_dir: Path
    rules_file: str | None
    dry_run: bool
    quiet: bool
    always_delete: bool
    never_delete: bool
    include_hidden: bool
    validated_rules: Rules | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def __post_init__(self):
        """Validate configuration after initialization"""
        if self.always_delete and self.never_delete:
            raise ValueError("always_delete and never_delete are mutually exclusive")

    @property
    def execution_mode(self) -> ExecutionMode:
        """Determine execution mode based on configuration"""
        if self.dry_run:
            return ExecutionMode.DRY_RUN
        elif self.always_delete or self.never_delete:
            return ExecutionMode.AUTOMATIC
        else:
            return ExecutionMode.INTERACTIVE

    @property
    def rules_file_path(self) -> Path | None:
        """Get rules file as Path object"""
        return Path(self.rules_file) if self.rules_file else None


def rules_parent_identities(rules_path: Path) -> set[tuple[int, int]]:
    """Protect directories containing either the configured link or its target."""
    parents = set(rules_path.parents) | set(rules_path.resolve(strict=True).parents)
    return {
        (info.st_dev, info.st_ino) for info in (parent.stat() for parent in parents)
    }
