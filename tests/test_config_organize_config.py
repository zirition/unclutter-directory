from pathlib import Path

import pytest

from unclutter_directory.config.organize_config import ExecutionMode, OrganizeConfig


def test_valid_config_creation(tmp_path):
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file="rules.yaml",
        dry_run=False,
        quiet=False,
        always_delete=False,
        never_delete=False,
        include_hidden=False,
    )

    assert config.target_dir == tmp_path
    assert config.rules_file == "rules.yaml"
    assert not config.dry_run
    assert not config.quiet
    assert not config.always_delete
    assert not config.never_delete
    assert not config.include_hidden


def test_mutually_exclusive_flags_validation_error(tmp_path):
    with pytest.raises(ValueError) as context:
        OrganizeConfig(
            target_dir=tmp_path,
            rules_file=None,
            dry_run=False,
            quiet=False,
            always_delete=True,
            never_delete=True,
            include_hidden=False,
        )

    assert "always_delete and never_delete are mutually exclusive" in str(context.value)


@pytest.mark.parametrize(
    "dry_run, always_delete, never_delete, expected_mode",
    [
        (True, False, False, ExecutionMode.DRY_RUN),
        (False, True, False, ExecutionMode.AUTOMATIC),
        (False, False, True, ExecutionMode.AUTOMATIC),
        (False, False, False, ExecutionMode.INTERACTIVE),
        (True, True, False, ExecutionMode.DRY_RUN),
    ],
    ids=[
        "dry_run_true",
        "always_delete_true",
        "never_delete_true",
        "interactive_default",
        "dry_run_overrides_always_delete",
    ],
)
def test_execution_mode(tmp_path, dry_run, always_delete, never_delete, expected_mode):
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file=None,
        dry_run=dry_run,
        quiet=False,
        always_delete=always_delete,
        never_delete=never_delete,
        include_hidden=False,
    )

    assert config.execution_mode == expected_mode


@pytest.mark.parametrize(
    "rules_file, expected",
    [
        ("custom_rules.yaml", Path("custom_rules.yaml")),
        (None, None),
    ],
    ids=["valid_path", "none"],
)
def test_rules_file_path(tmp_path, rules_file, expected):
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file=rules_file,
        dry_run=False,
        quiet=False,
        always_delete=False,
        never_delete=False,
        include_hidden=False,
    )

    assert config.rules_file_path == expected
