from unittest.mock import patch

import pytest

from unclutter_directory.execution.confirmation import InteractiveConfirmationHandler


@pytest.mark.parametrize(
    ("response", "expected"),
    [("a", True), ("never", False)],
    ids=["cache_all", "cache_never"],
)
def test_interactive_confirmation_handler_cache(response, expected):
    handler = InteractiveConfirmationHandler()

    with patch("builtins.input", return_value=response):
        result1 = handler.should_execute(
            context_info="test directory 1",
            prompt_template="Delete {context}? [Y/N/A/Never]: ",
            cache_key="key1",
            action_type="delete",
        )

    with patch("builtins.input") as mock_input:
        result2 = handler.should_execute(
            context_info="test directory 2",
            prompt_template="Delete {context}? [Y/N/A/Never]: ",
            cache_key="key1",
            action_type="delete",
        )
        mock_input.assert_not_called()

    assert result1 is expected
    assert result2 is expected


@pytest.mark.parametrize(
    ("response", "expected"),
    [("y", True), ("n", False)],
    ids=["yes_not_cached", "no_not_cached"],
)
def test_interactive_confirmation_handler_no_cache_for_yes_no(response, expected):
    handler = InteractiveConfirmationHandler()

    with patch("builtins.input", return_value=response) as mock_input:
        result1 = handler.should_execute(
            context_info="test directory 1",
            prompt_template="Delete {context}? [Y/N/A/Never]: ",
            cache_key="key1",
            action_type="delete",
        )
        result2 = handler.should_execute(
            context_info="test directory 2",
            prompt_template="Delete {context}? [Y/N/A/Never]: ",
            cache_key="key1",
            action_type="delete",
        )
        assert mock_input.call_count == 2

    assert result1 is expected
    assert result2 is expected


def test_interactive_confirmation_handler_non_delete_always_true():
    handler = InteractiveConfirmationHandler()

    with patch("builtins.input") as mock_input:
        result1 = handler.should_execute(
            context_info="test file",
            prompt_template="",
            cache_key=None,
            action_type="move",
        )
        result2 = handler.should_execute(
            context_info="test file",
            prompt_template="",
            cache_key=None,
            action_type="compress",
        )
        mock_input.assert_not_called()

    assert result1 is True
    assert result2 is True
