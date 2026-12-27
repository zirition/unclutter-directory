"""Tests for ArchiveDirectoryComparator."""

import gzip
import tarfile
import tempfile
import zipfile
from pathlib import Path

import pytest

from unclutter_directory.comparison import ArchiveDirectoryComparator, ComparisonResult


@pytest.fixture
def comparator_and_root():
    temp_dir = tempfile.TemporaryDirectory()
    root = Path(temp_dir.name)
    comparator = ArchiveDirectoryComparator()
    yield comparator, root
    temp_dir.cleanup()


def _create_archive(path: Path, extension: str) -> None:
    if extension == ".zip":
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("file1.txt", "content")
        return

    import py7zr

    with py7zr.SevenZipFile(path, "w") as szf:
        szf.writestr("file1.txt", "content")


def test_no_duplicates_found(comparator_and_root):
    """Test when no archive-directory pairs exist."""
    comparator, root = comparator_and_root
    result = comparator.find_potential_duplicates(root)
    assert len(result) == 0


@pytest.mark.parametrize(
    ("suffix", "mode"),
    [
        (".tar.gz", "w:gz"),
        (".tar.bz2", "w:bz2"),
        (".tar.xz", "w:xz"),
    ],
)
def test_find_duplicate_with_compound_tar_extension(comparator_and_root, suffix, mode):
    comparator, root = comparator_and_root
    directory = root / "example"
    directory.mkdir()
    (directory / "file.txt").write_text("content")
    archive_path = root / f"example{suffix}"
    with tarfile.open(archive_path, mode) as archive:
        archive.add(directory, arcname=directory.name)

    assert comparator.find_potential_duplicates(root) == [(archive_path, directory)]
    assert comparator.compare_archive_and_directory(archive_path, directory).identical


def test_gzip_with_embedded_name_matches_renamed_archive(comparator_and_root):
    comparator, root = comparator_and_root
    directory = root / "renamed"
    directory.mkdir()
    content = b"gzip content"
    (directory / "original.txt").write_bytes(content)

    archive_path = root / "renamed.gz"
    with (
        archive_path.open("wb") as raw,
        gzip.GzipFile(filename="original.txt", mode="wb", fileobj=raw) as archive,
    ):
        archive.write(content)

    result = comparator.compare_archive_and_directory(archive_path, directory)

    assert result.identical


@pytest.mark.parametrize("extension", [".zip", ".7z"])
def test_without_matching_directory(comparator_and_root, extension):
    """Test archive file without corresponding directory."""
    comparator, root = comparator_and_root
    _create_archive(root / f"test{extension}", extension)

    result = comparator.find_potential_duplicates(root)
    assert len(result) == 0


@pytest.mark.parametrize("extension", [".zip", ".7z"])
def test_with_matching_directory(comparator_and_root, extension):
    """Test archive file with corresponding directory."""
    comparator, root = comparator_and_root
    test_dir = root / "test"
    test_dir.mkdir()
    archive_path = root / f"test{extension}"
    _create_archive(archive_path, extension)

    result = comparator.find_potential_duplicates(root)
    assert len(result) == 1
    assert result[0][0] == archive_path
    assert result[0][1] == test_dir


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            {
                "identical": True,
                "files": [("file1.txt", "content1"), ("file2.txt", "content2")],
            },
            id="identical",
        ),
        pytest.param(
            {
                "identical": False,
                "files": [("file1.txt", "content1")],
                "zip_files": [("file2.txt", "different content")],
            },
            id="different",
        ),
    ],
)
def test_compare_structures(comparator_and_root, case):
    """Test comparison of structures."""
    comparator, root = comparator_and_root
    test_dir = root / "test"
    test_dir.mkdir()
    for filename, content in case.get("files", []):
        (test_dir / filename).write_text(content)

    zip_path = root / "test.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for filename, content in case.get("files", []):
            zf.writestr(filename, content)
        for filename, content in case.get("zip_files", []):
            zf.writestr(filename, content)

    result = comparator.compare_archive_and_directory(zip_path, test_dir)
    assert result.identical == case["identical"]
    if case["identical"]:
        assert len(result.differences) == 0
    else:
        assert len(result.differences) > 0


def test_unsupported_archive_format(comparator_and_root):
    """Test handling of unsupported archive format."""
    comparator, root = comparator_and_root
    test_dir = root / "test"
    test_dir.mkdir()
    unsupported_path = root / "test.tar"
    unsupported_path.write_text("fake archive")

    result = comparator.compare_archive_and_directory(unsupported_path, test_dir)
    assert not result.identical
    assert "Unsupported archive format" in result.differences[0]


def test_same_size_content_mismatch_is_not_identical(comparator_and_root):
    comparator, root = comparator_and_root
    directory = root / "same-size"
    directory.mkdir()
    (directory / "item.txt").write_text("abcd")
    archive_path = root / "same-size.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("item.txt", "wxyz")

    result = comparator.compare_archive_and_directory(archive_path, directory)

    assert not result.identical
    assert any("Content mismatch" in difference for difference in result.differences)


def test_hidden_entries_are_not_safe_to_delete(comparator_and_root):
    comparator, root = comparator_and_root
    directory = root / "hidden"
    directory.mkdir()
    (directory / "visible.txt").write_text("content")
    (directory / ".keep").write_text("unique")
    archive_path = root / "hidden.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("visible.txt", "content")

    result = comparator.compare_archive_and_directory(archive_path, directory)

    assert not result.identical
    assert any("Hidden entry" in difference for difference in result.differences)


def test_unique_empty_directory_is_not_safe_to_delete(comparator_and_root):
    comparator, root = comparator_and_root
    directory = root / "empty"
    directory.mkdir()
    (directory / "item.txt").write_text("content")
    (directory / "unlisted").mkdir()
    archive_path = root / "empty.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("item.txt", "content")

    result = comparator.compare_archive_and_directory(archive_path, directory)

    assert not result.identical
    assert any(
        "Extra in directory: unlisted/" in difference
        for difference in result.differences
    )


def test_corrupt_archive_is_not_safe_to_delete(comparator_and_root):
    comparator, root = comparator_and_root
    directory = root / "corrupt"
    directory.mkdir()
    archive_path = root / "corrupt.zip"
    archive_path.write_bytes(b"not a zip")

    result = comparator.compare_archive_and_directory(archive_path, directory)

    assert not result.identical
    assert "Archive contents could not be verified" in result.differences


def test_compare_summary(comparator_and_root):
    """Test comparison summary generation."""
    comparator, root = comparator_and_root
    result1 = ComparisonResult(root / "test1.zip", root / "test1", True, [], [], [])
    result2 = ComparisonResult(
        root / "test2.zip", root / "test2", False, [], [], ["difference"]
    )

    summary = comparator.get_comparison_summary([result1, result2])
    assert summary["total_comparisons"] == 2
    assert summary["identical"] == 1
    assert summary["different"] == 1
    assert summary["identical_percentage"] == 50.0


@pytest.mark.parametrize("prefix", ["", "project/"])
def test_nested_empty_directory_implies_missing_parents(tmp_path, prefix):
    directory = tmp_path / "project"
    (directory / "a/b/c").mkdir(parents=True)
    archive = tmp_path / "project.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(prefix + "a/", "")
        zf.writestr(prefix + "a/b/c/", "")
    comparator = ArchiveDirectoryComparator()
    result = comparator.compare_archive_and_directory(archive, directory)
    assert result.identical, result.differences
    (directory / "a/b/extra").mkdir()
    result = comparator.compare_archive_and_directory(archive, directory)
    assert not result.identical
    assert "Extra in directory: a/b/extra/" in result.differences
