import zipfile

import pytest

from unclutter_directory.comparison.archive_directory_comparator import (
    ArchiveDirectoryComparator,
)


@pytest.mark.parametrize(
    ("directory_name", "archive_name"),
    [("Imágenes", "Ima\u0301genes"), ("Ima\u0301genes", "Imágenes")],
    ids=["nfc_directory", "nfd_directory"],
)
def test_comparator_normalizes_unicode_filenames(
    tmp_path, directory_name, archive_name
):
    dir_path = tmp_path / directory_name
    dir_path.mkdir()
    (dir_path / "test1.txt").write_text("content1")
    (dir_path / "test2.txt").write_text("content2")

    archive_path = tmp_path / f"{directory_name}.zip"
    with zipfile.ZipFile(archive_path, "w") as z:
        z.writestr(f"{archive_name}/", "")
        z.writestr(f"{archive_name}/test1.txt", "content1")
        z.writestr(f"{archive_name}/test2.txt", "content2")

    comparator = ArchiveDirectoryComparator()
    result = comparator.compare_archive_and_directory(archive_path, dir_path)

    assert result.identical, (
        f"Files should be identical but found differences: {result.differences}"
    )


def test_unicode_normalization_in_comparator():
    comparator = ArchiveDirectoryComparator()
    combining = "Ima\u0301genes"
    precomposed = "Imágenes"

    assert comparator._normalize_unicode(combining) == comparator._normalize_unicode(
        precomposed
    )
