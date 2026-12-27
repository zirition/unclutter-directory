from pathlib import Path
from unittest.mock import patch

import pytest

from unclutter_directory.file_operations.file_collector import FileCollector


@pytest.mark.parametrize(
    ("include_hidden", "expect_hidden"),
    [(False, False), (True, True)],
    ids=["exclude_hidden", "include_hidden"],
)
def test_collect_hidden_filtering(tmp_path, include_hidden, expect_hidden):
    visible = tmp_path / "file1.txt"
    visible.write_text("content1")
    hidden = tmp_path / ".hiddenfile"
    hidden.write_text("hidden content")

    collected = FileCollector(include_hidden=include_hidden).collect(tmp_path)
    assert visible in collected
    assert (hidden in collected) is expect_hidden


def test_collect_includes_all_files(tmp_path):
    file1 = tmp_path / "file1.txt"
    file1.write_text("content1")
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text("rules content")

    collected = FileCollector().collect(tmp_path)
    assert file1 in collected
    assert rules_file in collected


def test_collect_permission_error(tmp_path):
    with (
        patch.object(Path, "iterdir", side_effect=PermissionError),
        pytest.raises(PermissionError),
    ):
        FileCollector().collect(tmp_path)


def test_collect_os_error(tmp_path):
    with (
        patch.object(Path, "iterdir", side_effect=OSError("fail")),
        pytest.raises(OSError),
    ):
        FileCollector().collect(tmp_path)


def test_collect_empty_directory(tmp_path):
    collected = FileCollector().collect(tmp_path)
    assert collected == []


def test_collect_only_hidden_files(tmp_path):
    hidden_file = tmp_path / ".hiddenfile"
    hidden_file.write_text("hidden content")

    assert FileCollector(include_hidden=False).collect(tmp_path) == []
    assert hidden_file in FileCollector(include_hidden=True).collect(tmp_path)


def test_collect_with_symbolic_link(tmp_path):
    target_file = tmp_path / "target.txt"
    target_file.write_text("target content")
    symlink = tmp_path / "symlink.txt"
    try:
        symlink.symlink_to(target_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks not supported on this platform")

    collected = FileCollector().collect(tmp_path)
    assert target_file in collected
    assert symlink in collected


def test_collect_files_with_unusual_names(tmp_path):
    filenames = [
        "file with spaces.txt",
        "unicodé_файл.txt",
        "special_!@#$%^&*().txt",
        "1234567890.txt",
    ]
    for name in filenames:
        (tmp_path / name).write_text("content")

    collected = FileCollector().collect(tmp_path)
    for name in filenames:
        assert tmp_path / name in collected


def test_collect_with_file_path_instead_of_directory(tmp_path):
    file1 = tmp_path / "file1.txt"
    file1.write_text("content1")
    with pytest.raises(NotADirectoryError):
        FileCollector().collect(file1)


def test_collect_nonexistent_path(tmp_path):
    nonexistent_path = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        FileCollector().collect(nonexistent_path)
