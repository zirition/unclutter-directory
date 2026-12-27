"""Tests for ArchiveDirectoryComparator with ZIP directory entries."""

import zipfile

import pytest

from unclutter_directory.comparison import ArchiveDirectoryComparator


@pytest.mark.parametrize(
    "include_directory_entries",
    [False, True],
    ids=["without_directory_entries", "with_directory_entries"],
)
def test_zip_directory_entries(tmp_path, include_directory_entries):
    test_dir = tmp_path / "test_dir"
    (test_dir / "subdir1").mkdir(parents=True)
    (test_dir / "subdir2").mkdir()
    (test_dir / "file1.txt").write_text("content1")
    (test_dir / "subdir1" / "file2.txt").write_text("content2")
    (test_dir / "subdir2" / "file3.txt").write_text("content3")

    zip_path = tmp_path / "test.zip"
    with zipfile.ZipFile(zip_path, "w") as zipf:
        if include_directory_entries:
            zipf.writestr("subdir1/", "")
            zipf.writestr("subdir2/", "")
        zipf.write(test_dir / "file1.txt", "file1.txt")
        zipf.write(test_dir / "subdir1" / "file2.txt", "subdir1/file2.txt")
        zipf.write(test_dir / "subdir2" / "file3.txt", "subdir2/file3.txt")

    comparator = ArchiveDirectoryComparator()
    result = comparator.compare_archive_and_directory(zip_path, test_dir)

    assert result.identical, (
        f"Structures should be identical but have differences: {result.differences}"
    )
    assert len(result.differences) == 0
