import os
from unittest.mock import patch

import pytest

from unclutter_directory.config.organize_config import OrganizeConfig
from unclutter_directory.validation.rules_validator import RulesFileValidator


@pytest.fixture
def validator():
    return RulesFileValidator()


@pytest.fixture
def make_config(tmp_path):
    def inner(rules_file=None):
        return OrganizeConfig(
            target_dir=tmp_path,
            rules_file=rules_file,
            dry_run=False,
            quiet=False,
            always_delete=False,
            never_delete=False,
            include_hidden=False,
        )

    return inner


def test_no_rules_file_and_no_default(make_config, validator):
    config = make_config(rules_file=None)
    errors = validator.validate(config)
    assert (
        "No rules file specified and no default .unclutter_rules.yaml found in target directory"
        in errors
    )


def test_rules_file_not_exist(make_config, validator):
    config = make_config(rules_file="/nonexistent.yaml")
    errors = validator.validate(config)
    assert any("does not exist" in e for e in errors)


def test_rules_file_is_directory(make_config, validator, tmp_path):
    config = make_config(rules_file=str(tmp_path))
    errors = validator.validate(config)
    assert any("not a regular file" in e for e in errors)


def test_rules_file_too_large(make_config, validator, tmp_path):
    large_file = tmp_path / "large.yaml"
    large_file.write_bytes(b"0" * (11 * 1024 * 1024))
    config = make_config(rules_file=str(large_file))
    errors = validator.validate(config)
    assert any("too large" in e for e in errors)


def test_rules_file_empty(make_config, validator, tmp_path):
    empty_file = tmp_path / "empty.yaml"
    empty_file.touch()
    config = make_config(rules_file=str(empty_file))
    errors = validator.validate(config)
    assert any("empty" in e for e in errors)


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="Root can read files regardless of permissions",
)
def test_rules_file_not_readable(make_config, validator, tmp_path):
    no_read_file = tmp_path / "no_read.yaml"
    no_read_file.write_bytes(b"some content")
    os.chmod(no_read_file, 0o200)
    config = make_config(rules_file=str(no_read_file))
    errors = validator.validate(config)
    assert any("not readable" in e for e in errors)


def test_load_rules_invalid_yaml(make_config, validator, tmp_path):
    default_file = tmp_path / ".unclutter_rules.yaml"
    default_file.write_text("invalid: [unclosed")
    config = make_config(rules_file=None)
    errors = validator.validate(config)
    assert any("Failed to load rules" in e or "Unexpected error" in e for e in errors)


def test_load_rules_empty_or_not_list(make_config, validator, tmp_path):
    config = make_config(rules_file=None)
    default_file = tmp_path / ".unclutter_rules.yaml"
    default_file.write_text("   ")
    config.rules_file = str(default_file)
    errors = validator.validate(config)
    assert any("Failed to load rules" in e for e in errors)

    default_file.write_text("key: value")
    config.rules_file = str(default_file)
    errors = validator.validate(config)
    assert any("Failed to load rules" in e for e in errors)


@patch("unclutter_directory.validation.rules_validator.validate_rules_file")
def test_rules_file_with_validation_errors(
    mock_validate_rules_file, make_config, validator, tmp_path
):
    config = make_config(rules_file=None)
    default_file = tmp_path / ".unclutter_rules.yaml"
    default_file.write_text(
        "- name: rule1\n  conditions:\n    larger: 10MB\n  action:\n    type: move\n    target: /dest"
    )
    config.rules_file = str(default_file)
    mock_validate_rules_file.return_value = ["Invalid size value"]
    errors = validator.validate(config)
    mock_validate_rules_file.assert_called_once()
    assert any("Invalid size value" in e for e in errors)


@pytest.mark.parametrize(
    "exc, expected_substring",
    [
        (MemoryError(), "too large to load into memory"),
        (PermissionError("denied"), "Permission denied reading rules file"),
        (OSError("disk error"), "OS error reading rules file"),
        (ValueError("unexpected"), "Unexpected error validating rules file"),
    ],
)
def test_exceptions_handling(make_config, validator, tmp_path, exc, expected_substring):
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        "- name: rule1\n  conditions:\n    end: .tmp\n  action:\n    type: delete\n"
    )
    config = make_config(rules_file=str(rules_file))
    with patch.object(validator, "_load_rules", side_effect=exc):
        errors = validator.validate(config)
    assert any(expected_substring in error for error in errors)
