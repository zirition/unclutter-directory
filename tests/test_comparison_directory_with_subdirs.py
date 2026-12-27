"""Tests for comparing archive files with subdirectories."""

import importlib.util
from pathlib import Path

import pytest

from unclutter_directory.comparison import ArchiveDirectoryComparator


def _tracked_structure(root: Path) -> Path:
    test_dir = root / "test_structure"
    (test_dir / "subdir1").mkdir(parents=True)
    (test_dir / "subdir2").mkdir()
    fixture_dir = Path("tests/data/test_structure")
    for relative_path in (
        "file1.txt",
        "file2.txt",
        "file3.txt",
        "subdir1/file2.txt",
        "subdir2/file3.txt",
    ):
        destination = test_dir / relative_path
        destination.write_bytes((fixture_dir / relative_path).read_bytes())
    return test_dir


@pytest.mark.parametrize(
    "archive_name",
    [
        "test_with_subdirs.zip",
        "test_with_subdirs.7z",
        pytest.param(
            "test_with_subdirs.rar",
            marks=pytest.mark.skipif(
                importlib.util.find_spec("rarfile") is None,
                reason="rarfile not available",
            ),
        ),
    ],
)
def test_archive_with_subdirectories_real_file(tmp_path, archive_name):
    archive_path = Path("tests/data/archives") / archive_name
    test_dir = _tracked_structure(tmp_path)

    comparator = ArchiveDirectoryComparator()
    result = comparator.compare_archive_and_directory(archive_path, test_dir)

    assert result.identical
    assert len(result.differences) == 0
