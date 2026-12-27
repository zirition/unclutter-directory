import re
from typing import Any

import yaml

from unclutter_directory.commons.aliases import Rules
from unclutter_directory.commons.logging import logger
from unclutter_directory.commons.parsers import parse_size, parse_time

VALID_CONDITIONS = {
    "start",
    "end",
    "contain",
    "regex",
    "larger",
    "smaller",
    "older",
    "newer",
}
BOOLEAN_FIELDS = (
    "case_sensitive",
    "check_archive",
    "is_directory",
    "delete_unpacked_on_match",
)
RULE_FIELDS = {"name", "description", "conditions", "action", *BOOLEAN_FIELDS}
VALID_ACTIONS = {"move", "delete", "compress"}


def load_rules_yaml(rules_file: str) -> Rules | None:
    """Load rules from a UTF-8 YAML file and verify it is a non-empty list."""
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

        if not rules:
            logger.error("Rules file contains empty list")
            return None

        return rules

    except yaml.YAMLError as e:
        logger.error(f"YAML parsing error in rules file '{rules_file}': {e}")
        return None
    except UnicodeDecodeError as e:
        logger.error(f"Encoding error reading rules file '{rules_file}': {e}")
        return None


def _get_rule_identifier(rule_num: int, rule: dict) -> str:
    """Return the rule name when valid, otherwise its 1-based number."""
    if not isinstance(rule, dict):
        return f"#{rule_num}"

    name = rule.get("name")
    if name is not None and isinstance(name, str) and len(name.strip()) > 0:
        return name
    return f"#{rule_num}"


def _validate_condition(rule_num: int, key: str, value: str, rule: dict) -> list[str]:
    """Validate a condition value according to its key."""
    errors = []
    rule_id = _get_rule_identifier(rule_num, rule)

    if key in {"larger", "smaller"}:
        try:
            parse_size(value)
        except ValueError as e:
            errors.append(
                f"Rule {rule_id}: Invalid size value '{value}' for '{key}' - {e}"
            )

    elif key in {"older", "newer"}:
        try:
            parse_time(value)
        except ValueError as e:
            errors.append(
                f"Rule {rule_id}: Invalid time value '{value}' for '{key}' - {e}"
            )

    elif key == "regex":
        try:
            re.compile(value)
        except re.error as e:
            errors.append(f"Rule {rule_id}: Invalid regex pattern '{value}' - {e}")

    return errors


def _validate_action(rule_num: int, action: dict[str, Any], rule: dict) -> list[str]:
    """Validate an action dictionary from a rule."""
    errors = []
    rule_id = _get_rule_identifier(rule_num, rule)
    for key in action:
        if key not in {"type", "target"}:
            errors.append(f"Rule {rule_id}: Unknown action field {key!r}")
    action_type = action.get("type")

    if not action_type:
        errors.append(f"Rule {rule_id}: Action missing required 'type' field")
    elif not isinstance(action_type, str) or action_type not in VALID_ACTIONS:
        errors.append(
            f"Rule {rule_id}: Invalid action type '{action_type}' - valid options: {', '.join(VALID_ACTIONS)}"
        )
    elif action_type in ["move", "compress"] and not action.get("target"):
        errors.append(
            f"Rule {rule_id}: '{action_type}' action requires 'target' parameter"
        )

    target = action.get("target")
    if target is not None and not isinstance(target, str):
        errors.append(
            f"Rule {rule_id}: Target must be a string, got {type(target).__name__}"
        )

    # Validate target path safety (reject parent directory traversal segments)
    if target and isinstance(target, str):
        path_parts = re.split(r"[/\\]", target)
        if any(part == ".." for part in path_parts):
            errors.append(f"Rule {rule_id}: Target path contains suspicious patterns")

    return errors


def validate_rules_file(rules: list) -> list[str]:
    """Validate a rules file structure and content."""
    errors = []

    if not isinstance(rules, list):
        return ["Rules file must be a list of rule dictionaries"]

    if not rules:
        return ["Rules file cannot be empty - at least one rule must be defined"]

    for rule_num, rule in enumerate(rules, 1):
        rule_id = _get_rule_identifier(rule_num, rule)

        if not isinstance(rule, dict):
            errors.append(
                f"Rule {rule_id}: Must be a dictionary, got {type(rule).__name__}"
            )
            continue

        for key in rule:
            if key not in RULE_FIELDS:
                errors.append(f"Rule {rule_id}: Unknown rule field {key!r}")

        name = rule.get("name")
        if name is not None:
            if not isinstance(name, str):
                errors.append(
                    f"Rule #{rule_num}: 'name' must be a string, got {type(name).__name__}"
                )
            elif len(name.strip()) == 0:
                errors.append(f"Rule #{rule_num}: 'name' cannot be empty")
            elif len(name) > 200:
                errors.append(
                    f"Rule #{rule_num}: 'name' too long ({len(name)} chars, max 200)"
                )

        description = rule.get("description")
        if description is not None:
            if not isinstance(description, str):
                errors.append(
                    f"Rule {rule_id}: 'description' must be a string, got {type(description).__name__}"
                )
            elif len(description) > 1000:
                errors.append(
                    f"Rule {rule_id}: 'description' too long ({len(description)} chars, max 1000)"
                )

        conditions = rule.get("conditions", {})
        if not isinstance(conditions, dict):
            errors.append(
                f"Rule {rule_id}: 'conditions' must be a dictionary, got {type(conditions).__name__}"
            )
            continue

        if not conditions:
            errors.append(f"Rule {rule_id}: Rule must contain at least one condition")

        for key, value in conditions.items():
            if key not in VALID_CONDITIONS:
                errors.append(
                    f"Rule {rule_id}: Invalid condition '{key}' - valid options: {', '.join(VALID_CONDITIONS)}"
                )
                continue

            if value is None or value == "":
                errors.append(
                    f"Rule {rule_id}: Condition '{key}' cannot have empty value"
                )
                continue
            if not isinstance(value, str):
                errors.append(f"Rule {rule_id}: Condition '{key}' must be a string")
                continue

            errors.extend(_validate_condition(rule_num, key, value, rule))

        action = rule.get("action")
        if not action:
            errors.append(f"Rule {rule_id}: Rule must contain 'action' field")
        elif not isinstance(action, dict):
            errors.append(
                f"Rule {rule_id}: 'action' must be a dictionary, got {type(action).__name__}"
            )
        else:
            errors.extend(_validate_action(rule_num, action, rule))

        for field in BOOLEAN_FIELDS:
            value = rule.get(field)
            if value is not None and not isinstance(value, bool):
                errors.append(
                    f"Rule {rule_id}: '{field}' must be boolean, got {type(value).__name__}"
                )

    if errors:
        logger.error("Rules validation failed with %d errors:", len(errors))
        for error in errors:
            logger.error("• %s", error)

    return errors
