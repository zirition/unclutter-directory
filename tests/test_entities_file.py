import os
import zipfile
from datetime import datetime, timedelta

import pytest

from unclutter_directory.entities.compressed_archive import ZipArchive
from unclutter_directory.entities.file import File


@pytest.fixture
def create_zip_file(tmp_path):
    def _create_zip(contents):
        zip_path = tmp_path / "test.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for name, data in contents.items():
                if name.endswith("/"):
                    zf.writestr(name, "")
                else:
                    zf.writestr(name, data)
        return zip_path

    return _create_zip


@pytest.mark.parametrize(
    "path_type, expected_size, expected_is_dir",
    [
        ("file", 12, False),
        ("empty_dir", 0, True),
    ],
)
def test_file_properties(tmp_path, path_type, expected_size, expected_is_dir):
    if path_type == "file":
        test_path = tmp_path / "test.txt"
        test_path.write_text("Test content")
    else:
        test_path = tmp_path / "empty"
        test_path.mkdir()

    file_obj = File.from_path(test_path)
    assert file_obj.size == expected_size
    assert file_obj.is_directory == expected_is_dir
    if not expected_is_dir:
        assert file_obj.name == "test.txt"


def test_directory_size_calculation(tmp_path):
    dir_path = tmp_path / "dir"
    dir_path.mkdir()
    (dir_path / "file1.txt").write_text("Content")
    subdir = dir_path / "subdir"
    subdir.mkdir()
    (subdir / "file2.txt").write_text("Longer content")

    dir_obj = File.from_path(dir_path)
    assert dir_obj.size == 21
    assert dir_obj.is_directory


def test_directory_date_calculation(tmp_path):
    test_dir = tmp_path / "dated"
    test_dir.mkdir()

    old_file = test_dir / "old.txt"
    old_file.touch()
    old_time = datetime.now() - timedelta(days=10)
    os.utime(old_file, (old_time.timestamp(), old_time.timestamp()))

    new_file = test_dir / "new.txt"
    new_file.touch()

    dir_obj = File.from_path(test_dir)
    assert dir_obj.date == new_file.stat().st_mtime


def test_zip_file_extraction(tmp_path, create_zip_file):
    entries = {
        "file.txt": "Content",
        "empty_dir/": "",
        "nested/file.txt": "Nested content",
        "zero.txt": "",
    }
    expected_files = {
        "file.txt": 7,
        "empty_dir/": 0,
        "nested/file.txt": 14,
        "zero.txt": 0,
    }
    zip_path = create_zip_file(entries)
    zip_file = File.from_path(zip_path)
    archive = ZipArchive()
    files = archive.get_files(zip_file)

    assert {f.name for f in files} == set(expected_files)
    for f in files:
        assert f.size == expected_files[f.name]


def test_corrupted_zip_handling(caplog, tmp_path):
    corrupt_zip = tmp_path / "corrupt.zip"
    corrupt_zip.write_bytes(b"invalid data")

    archive = ZipArchive()
    files = archive.get_files(File.from_path(corrupt_zip))
    assert len(files) == 0
    assert "Error reading zip file" in caplog.text


def test_special_characters_in_archives(tmp_path, create_zip_file):
    special_names = ["fißéñâme.txt", "space name.txt"]
    contents = dict.fromkeys(special_names, "Content")
    zip_path = create_zip_file(contents)
    archive = ZipArchive()
    files = archive.get_files(File.from_path(zip_path))
    assert len(files) == len(special_names)
    assert all(name in [f.name for f in files] for name in special_names)


def test_large_directory_size(tmp_path):
    test_dir = tmp_path / "large"
    test_dir.mkdir()

    for i in range(1000):
        (test_dir / f"file_{i}.txt").touch()

    dir_obj = File.from_path(test_dir)
    assert dir_obj.size == 0
    assert dir_obj.is_directory


@pytest.mark.parametrize(
    "date_tuple, expected_year, expected_month, expected_day, expected_hour, expected_minute, expected_second",
    [
        ((2023, 10, 15, 14, 30, 45), 2023, 10, 15, 14, 30, 45),
        ((2023, 1, 0), 2022, 12, 31, 0, 0, 0),
        ((2023, 1, -1), 2022, 12, 30, 0, 0, 0),
        ((2023, 4, 32), 2023, 5, 2, 0, 0, 0),
        ((2023, 2, 30), 2023, 3, 2, 0, 0, 0),
        ((2024, 2, 30), 2024, 3, 1, 0, 0, 0),
        ((0, 0, 1, 25, 60, 60), 1970, 1, 1, 23, 59, 59),
        ((2023, 1, -30), 2022, 12, 1, 0, 0, 0),
        ((2023, 1, 100), 2023, 4, 10, 0, 0, 0),
    ],
)
def test_date_tuple_normalization(
    tmp_path,
    date_tuple,
    expected_year,
    expected_month,
    expected_day,
    expected_hour,
    expected_minute,
    expected_second,
):
    file_obj = File(tmp_path, "dummy.txt", date_tuple, 0)

    expected_date = datetime(
        expected_year,
        expected_month,
        expected_day,
        expected_hour,
        expected_minute,
        expected_second,
    )
    expected_timestamp = expected_date.timestamp()

    assert abs(file_obj.date - expected_timestamp) < 1e-6


def test_date_tuple_normalization_raises_value_error(tmp_path):
    with pytest.raises(ValueError):
        File(tmp_path, "dummy.txt", (9999, 12, 32), 0)
