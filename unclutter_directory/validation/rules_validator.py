import os
from pathlib import Path

import yaml

from ..commons import get_logger
from ..commons.aliases import Rules
from ..commons.validations import validate_rules_file
from ..config.organize_config import OrganizeConfig
from .base import Validator

logger = get_logger()


class RulesFileValidator(Validator):
    """Validate rules file existence, format, and content."""

    def validate(self, config: OrganizeConfig) -> list[str]:
        """Validate the configured rules file and return any errors."""
        errors = []

        if not config.rules_file:
            default_rules = config.target_dir / ".unclutter_rules.yaml"
            if default_rules.exists():
                config.rules_file = str(default_rules)
            else:
                errors.append(
                    "No rules file specified and no default .unclutter_rules.yaml found in target directory"
                )
                return errors

        rules_path = Path(config.rules_file)

        if not rules_path.exists():
            errors.append(f"Rules file does not exist: {config.rules_file}")
            return errors

        if not rules_path.is_file():
            errors.append(f"Rules path is not a regular file: {config.rules_file}")
            return errors

        file_size = rules_path.stat().st_size
        if file_size > 10 * 1024 * 1024:  # 10MB limit
            errors.append(
                f"Rules file too large ({file_size / (1024 * 1024):.1f}MB, max 10MB)"
            )
            return errors

        if file_size == 0:
            errors.append("Rules file is empty")
            return errors

        if not os.access(rules_path, os.R_OK):
            errors.append(f"Rules file is not readable: {config.rules_file}")
            return errors

        try:
            rules = self._load_rules(config.rules_file)
            if rules is None:
                errors.append("Failed to load rules from file")
                return errors

            validation_errors = validate_rules_file(rules)
            if validation_errors:
                errors.extend(validation_errors)

        except MemoryError:
            errors.append("Rules file too large to load into memory")
        except PermissionError:
            errors.append(f"Permission denied reading rules file: {config.rules_file}")
        except OSError as e:
            errors.append(f"OS error reading rules file: {e}")
        except Exception as e:
            errors.append(f"Unexpected error validating rules file: {e}")

        return errors

    def _load_rules(self, rules_file: str) -> Rules | None:
        """Load rules from a UTF-8 YAML file."""
        try:
            with open(rules_file, encoding="utf-8") as f:
                content = f.read()
                if not content.strip():
                    logger.error("Rules file is empty or contains only whitespace")
                    return None

                rules = yaml.safe_load(content)

            if rules is None:
                logger.error("Rules file is empty (None content)")
                return None

            if not isinstance(rules, list):
                logger.error(
                    f"Rules file must contain a list of rules, got {type(rules).__name__}: {rules}"
                )
                return None

            if not rules:  # Empty list
                logger.error("Rules file contains empty list")
                return None

            return rules

        except yaml.YAMLError as e:
            logger.error(f"YAML parsing error in rules file '{rules_file}': {e}")
            return None
        except UnicodeDecodeError as e:
            logger.error(f"Encoding error reading rules file '{rules_file}': {e}")
            return None
