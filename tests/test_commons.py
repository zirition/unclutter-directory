import pytest

from unclutter_directory.commons.parsers import parse_size, parse_time
from unclutter_directory.commons.validations import validate_rules_file


@pytest.mark.parametrize("condition", ["end", "regex", "larger", "older"])
def test_validate_rules_rejects_non_string_conditions(condition):
    errors = validate_rules_file(
        [{"conditions": {condition: 123}, "action": {"type": "delete"}}]
    )
    assert errors == [f"Rule #1: Condition '{condition}' must be a string"]


@pytest.mark.parametrize("invalid_type", [["delete"], {"name": "delete"}])
def test_validate_rules_rejects_unhashable_action_types(invalid_type):
    errors = validate_rules_file(
        [{"conditions": {"end": ".tmp"}, "action": {"type": invalid_type}}]
    )
    assert len(errors) == 1
    assert "Invalid action type" in errors[0]


@pytest.mark.parametrize(
    "input_str, expected",
    [
        ("1KB", 1024),
        ("1MB", 1048576),
        ("1GB", 1073741824),
        ("1024", 1024),
        ("1 KB", 1024),
        ("1kb", 1024),
        ("1.5GB", 1610612736),
        ("0.5MB", 524288),
        ("2.5KB", 2560),
        ("0.25B", 0),
    ],
)
def test_parse_size_valid(input_str, expected):
    assert parse_size(input_str) == expected


@pytest.mark.parametrize(
    "input_str",
    [
        "invalid",
        "1.5.5GB",
        "1..5GB",
    ],
)
def test_parse_size_invalid(input_str):
    with pytest.raises(ValueError):
        parse_size(input_str)


@pytest.mark.parametrize(
    "input_str, expected",
    [
        ("1s", 1),
        ("1m", 60),
        ("1h", 3600),
        ("1d", 86400),
        ("60", 60),
        ("1 h", 3600),
        ("0.5h", 1800),
        ("1.5d", 129600),
        ("0.25m", 15),
    ],
)
def test_parse_time_valid(input_str, expected):
    assert parse_time(input_str) == expected


@pytest.mark.parametrize(
    "input_str",
    [
        "invalid",
        "0.5.5h",
        "1..5d",
    ],
)
def test_parse_time_invalid(input_str):
    with pytest.raises(ValueError):
        parse_time(input_str)


valid_rules = [
    {
        "conditions": {"larger": "1KB", "newer": "1d"},
        "action": {"type": "move", "target": "/path/to/target"},
        "check_archive": True,
    },
    {
        "conditions": {"larger": "10MB"},
        "action": {"type": "move", "target": "/path/to/target"},
    },
    {"conditions": {"contain": "keyword"}, "action": {"type": "delete"}},
    {
        "conditions": {"regex": "[a-z+]"},
        "action": {"type": "compress", "target": "."},
    },
    {
        "conditions": {"larger": "10MB"},
        "action": {"type": "compress", "target": "."},
    },
    {
        "conditions": {"larger": "10MB"},
        "action": {"type": "delete"},
        "check_archive": False,
    },
    {
        "conditions": {"larger": "10MB"},
        "action": {"type": "delete"},
        "check_archive": True,
    },
]


@pytest.mark.parametrize("rule", valid_rules)
def test_validate_rules_valid(rule):
    assert validate_rules_file([rule]) == []


@pytest.mark.parametrize(
    ("rule", "expected_error"),
    [
        ("not a dict", "Must be a dictionary"),
        (
            {"conditions": "not a dict", "action": {"type": "delete"}},
            "'conditions' must be a dictionary",
        ),
        (
            {"conditions": {"invalid": "value"}, "action": {"type": "delete"}},
            "Invalid condition 'invalid'",
        ),
        (
            {"conditions": {"larger": "invalid"}, "action": {"type": "delete"}},
            "Invalid size value",
        ),
        (
            {"conditions": {"newer": "invalid"}, "action": {"type": "delete"}},
            "Invalid time value",
        ),
        (
            {"conditions": {"regex": "["}, "action": {"type": "delete"}},
            "Invalid regex pattern",
        ),
        (
            {"conditions": {"end": ".tmp"}, "action": "not a dict"},
            "'action' must be a dictionary",
        ),
        (
            {"conditions": {"end": ".tmp"}, "action": {"type": "invalid"}},
            "Invalid action type",
        ),
        (
            {"conditions": {"end": ".tmp"}, "action": {"type": "move"}},
            "requires 'target' parameter",
        ),
        (
            {
                "conditions": {"end": ".tmp"},
                "action": {"type": "delete"},
                "check_archive": "not a bool",
            },
            "'check_archive' must be boolean",
        ),
        (
            {
                "conditions": {"end": ".tmp"},
                "action": {"type": "delete"},
                "check_archive": 42,
            },
            "'check_archive' must be boolean",
        ),
        (
            {"conditions": {}, "action": {"type": "delete"}},
            "at least one condition",
        ),
        (
            {"conditions": {"end": ".tmp"}},
            "must contain 'action' field",
        ),
    ],
)
def test_validate_rules_invalid(rule, expected_error):
    errors = validate_rules_file([rule])
    assert len(errors) == 1
    assert expected_error in errors[0]


def test_validate_rules_non_list():
    errors = validate_rules_file("not a list")
    assert errors == ["Rules file must be a list of rule dictionaries"]


@pytest.mark.parametrize(
    "rule, expected_error_count, expected_error_substring",
    [
        (
            {
                "conditions": {"larger": "10MB"},
                "action": {"type": "delete"},
                "delete_unpacked_on_match": True,
            },
            0,
            None,
        ),
        (
            {
                "conditions": {"larger": "10MB"},
                "action": {"type": "delete"},
                "delete_unpacked_on_match": False,
            },
            0,
            None,
        ),
        (
            {
                "conditions": {"larger": "10MB"},
                "action": {"type": "delete"},
                "delete_unpacked_on_match": "string",
            },
            1,
            "'delete_unpacked_on_match' must be boolean",
        ),
        (
            {
                "conditions": {"larger": "10MB"},
                "action": {"type": "delete"},
            },
            0,
            None,
        ),
    ],
)
def test_validate_rules_delete_unpacked_on_match(
    rule, expected_error_count, expected_error_substring
):
    errors = validate_rules_file([rule])
    assert len(errors) == expected_error_count
    if expected_error_substring:
        assert expected_error_substring in errors[0]
