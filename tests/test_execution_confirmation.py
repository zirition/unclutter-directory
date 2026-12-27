from unittest.mock import patch

import pytest

from unclutter_directory.execution.confirmation import (
    AutomaticConfirmationHandler,
    DryRunConfirmationHandler,
)


@pytest.mark.parametrize("action_type", ["delete", "move"])
def test_dry_run_handler(action_type):
    handler = DryRunConfirmationHandler()

    with patch("unclutter_directory.execution.confirmation.logger.info") as mock_logger:
        result = handler.should_execute(
            context_info="test file",
            prompt_template="",
            cache_key=None,
            action_type=action_type,
        )

        mock_logger.assert_called_once_with(
            f"[DRY RUN] Would {action_type} for test file"
        )
        assert result is False


def test_automatic_handler_delete_true():
    handler = AutomaticConfirmationHandler(always_confirm=True)

    result = handler.should_execute(
        context_info="test file",
        prompt_template="",
        cache_key=None,
        action_type="delete",
    )

    assert result is True


def test_automatic_handler_delete_false():
    handler = AutomaticConfirmationHandler(always_confirm=False)

    with patch("unclutter_directory.execution.confirmation.logger.info") as mock_logger:
        result = handler.should_execute(
            context_info="test file",
            prompt_template="",
            cache_key=None,
            action_type="delete",
        )

        mock_logger.assert_called_once_with(
            "Skipping delete action for test file (automatic mode)"
        )
        assert result is False


def test_automatic_handler_non_delete():
    handler_true = AutomaticConfirmationHandler(always_confirm=True)
    handler_false = AutomaticConfirmationHandler(always_confirm=False)

    result1 = handler_true.should_execute(
        context_info="test file", prompt_template="", cache_key=None, action_type="move"
    )
    result2 = handler_false.should_execute(
        context_info="test file",
        prompt_template="",
        cache_key=None,
        action_type="compress",
    )

    assert result1 is True
    assert result2 is True
