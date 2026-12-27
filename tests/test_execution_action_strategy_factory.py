from unittest.mock import Mock

import pytest

from unclutter_directory.commons import get_logger
from unclutter_directory.execution.action_strategies import (
    ActionStrategy,
    CompressStrategy,
    DeleteStrategy,
    MoveStrategy,
)
from unclutter_directory.execution.action_strategy_factory import ActionStrategyFactory


class MockStrategy(ActionStrategy):
    def execute(self, file_path, parent_path, target):
        pass

    def validate(self, file_path, target):
        return True


@pytest.fixture
def factory():
    original_strategies = ActionStrategyFactory._strategies.copy()
    try:
        yield ActionStrategyFactory()
    finally:
        ActionStrategyFactory._strategies = original_strategies


@pytest.mark.parametrize(
    ("action_name", "expected_class"),
    [
        ("move", MoveStrategy),
        ("delete", DeleteStrategy),
        ("compress", CompressStrategy),
    ],
)
def test_create_strategy(factory, action_name, expected_class):
    logger = Mock()
    strategy = factory.create_strategy(action_name, logger)
    assert isinstance(strategy, expected_class)
    assert strategy._logger is logger


def test_create_strategy_invalid_type(factory):
    strategy = factory.create_strategy("invalid_action", Mock())
    assert strategy is None


def test_get_available_actions(factory):
    assert factory.get_available_actions() == ["move", "delete", "compress"]


def test_is_action_supported_valid(factory):
    assert factory.is_action_supported("move")
    assert factory.is_action_supported("delete")
    assert factory.is_action_supported("compress")


def test_is_action_supported_invalid(factory):
    assert not factory.is_action_supported("invalid")
    assert not factory.is_action_supported("copy")
    assert not factory.is_action_supported("rename")


def test_register_strategy_success(factory):
    strategy_name = "unique_mock_strategy"
    factory.register_strategy(strategy_name, MockStrategy)

    strategy = factory.create_strategy(strategy_name, Mock())
    assert isinstance(strategy, MockStrategy)


def test_unregister_strategy_existing(factory):
    strategy_name = "unique_unregister_strategy"
    factory.register_strategy(strategy_name, MockStrategy)

    result = factory.unregister_strategy(strategy_name)
    assert result is True
    assert not factory.is_action_supported(strategy_name)
    assert factory.create_strategy(strategy_name) is None


def test_unregister_strategy_nonexistent(factory):
    result = factory.unregister_strategy("nonexistent")
    assert result is False


def test_get_strategy_class_existing(factory):
    assert factory.get_strategy_class("move") == MoveStrategy


def test_get_strategy_class_nonexistent(factory):
    assert factory.get_strategy_class("nonexistent") is None


def test_get_strategy_info(factory):
    info = factory.get_strategy_info()

    assert "move" in info
    assert "delete" in info
    assert "compress" in info
    assert info["move"] == "MoveStrategy"
    assert info["delete"] == "DeleteStrategy"
    assert info["compress"] == "CompressStrategy"


def test_create_strategy_without_logger(factory):
    strategy = factory.create_strategy("move")
    assert isinstance(strategy, MoveStrategy)
    assert strategy._logger is get_logger()


def test_get_strategy_class_case_sensitivity(factory):
    assert factory.get_strategy_class("MOVE") is None
    assert factory.get_strategy_class("move") is not None


@pytest.mark.parametrize(
    "invalid_strategy",
    [
        pytest.param("not_a_class", id="string"),
        pytest.param(None, id="none"),
        pytest.param(lambda: None, id="callable_not_class"),
    ],
)
def test_register_strategy_invalid(factory, invalid_strategy):
    with pytest.raises(ValueError):
        factory.register_strategy("mock", invalid_strategy)
