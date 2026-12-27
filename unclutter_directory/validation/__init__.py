"""Configuration validation."""

import os

from ..config.organize_config import OrganizeConfig
from .rules_validator import RulesFileValidator


def validate_organize_config(config: OrganizeConfig) -> list[str]:
    """Validate organize configuration and return any error messages."""
    errors: list[str] = []

    if config.always_delete and config.never_delete:
        errors.append("--always-delete and --never-delete are mutually exclusive")

    if not config.target_dir.exists():
        errors.append(f"Target directory {config.target_dir} does not exist")
    elif not config.target_dir.is_dir():
        errors.append(f"Target path {config.target_dir} is not a directory")
    else:
        if not os.access(config.target_dir, os.R_OK):
            errors.append(f"No read permission for directory {config.target_dir}")
        if not os.access(config.target_dir, os.W_OK):
            errors.append(f"No write permission for directory {config.target_dir}")

    # Run rules validation last because it may populate config.rules_file.
    errors.extend(RulesFileValidator().validate(config))
    return errors
