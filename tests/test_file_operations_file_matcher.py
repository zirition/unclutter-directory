import gzip
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from unclutter_directory.entities.compressed_archive import CompressedArchive
from unclutter_directory.entities.file import File
from unclutter_directory.file_operations.file_matcher import FileMatcher


@pytest.fixture
def data():
    now = time.time()
    file1 = File(
        path=Path("/some/path"),
        name="example1.txt",
        date=now - (1.5 * 60 * 60),
        size=1000,
    )
    file2 = File(
        path=Path("/some/path"),
        name="example2.zip",
        date=now - (1 * 60 * 60),
        size=2000,
    )

    file_in_zip = File(
        path=Path("/archive/path"),
        name="inside.txt",
        date=now,
        size=500,
    )

    return {
        "file1": file1,
        "file2": file2,
        "file_in_zip": file_in_zip,
        "rule_name_start": {"conditions": {"start": "example"}},
        "rule_name_end": {"conditions": {"end": ".txt"}},
        "rule_name_contain": {"conditions": {"contain": "ample"}},
        "rule_name_regex": {"conditions": {"regex": "^exampl.*"}},
        "rule_size_larger": {"conditions": {"larger": "500B"}},
        "rule_size_smaller": {"conditions": {"smaller": "150001B"}},
        "rule_age_older": {"conditions": {"older": "1h"}},
        "rule_age_newer": {"conditions": {"newer": "2h"}},
    }


@pytest.mark.parametrize(
    ("file_key", "rule_key"),
    [
        ("file1", "rule_name_start"),
        ("file1", "rule_name_end"),
        ("file1", "rule_name_contain"),
        ("file2", "rule_name_regex"),
        ("file1", "rule_size_larger"),
        ("file1", "rule_size_smaller"),
        ("file1", "rule_age_older"),
        ("file1", "rule_age_newer"),
    ],
)
def test_match_rule(data, file_key, rule_key):
    rule = data[rule_key]
    matched_rule = FileMatcher([rule]).match(data[file_key])
    assert matched_rule == rule


def test_no_match(data):
    matcher = FileMatcher([{"conditions": {"start": "non_existing"}}])
    matched_rule = matcher.match(data["file1"])
    assert matched_rule is None


def test_archive_match(data):
    with patch(
        "unclutter_directory.file_operations.file_matcher.get_archive_manager"
    ) as mock_get_archive:
        mock_archive_manager = MagicMock(spec=CompressedArchive)
        mock_archive_manager.get_files.return_value = [data["file_in_zip"]]
        mock_get_archive.return_value = mock_archive_manager

        rule_check_archive = {
            "conditions": {"start": "inside"},
            "check_archive": True,
        }
        matched_rule = FileMatcher([rule_check_archive]).match(data["file2"])
        assert matched_rule == rule_check_archive


def test_gzip_archive_match(tmp_path):
    archive_path = tmp_path / "sample.iso.gz"
    with gzip.open(archive_path, "wb") as gz:
        gz.write(b"hello world")

    file_obj = File.from_path(archive_path)
    rule_check_archive = {
        "conditions": {"end": ".iso"},
        "check_archive": True,
    }
    matched_rule = FileMatcher([rule_check_archive]).match(file_obj)
    assert matched_rule == rule_check_archive


@pytest.mark.parametrize(
    ("condition", "filename"),
    [
        ({"start": "example"}, "EXAMPLE1.TXT"),
        ({"end": ".txt"}, "EXAMPLE2.TXT"),
        ({"contain": "AMPLE"}, "Example1.txt"),
        ({"regex": "^exampl.*"}, "EXAMPL2.ZIP"),
    ],
    ids=["start", "end", "contain", "regex"],
)
def test_match_case_insensitive(condition, filename):
    rule = {"conditions": condition}
    file_obj = File(Path("/some/path"), filename, time.time(), 1000)
    assert FileMatcher([rule]).match(file_obj) == rule


@pytest.mark.parametrize(
    ("condition", "filename"),
    [
        ({"start": "example"}, "EXAMPLE1.TXT"),
        ({"end": ".txt"}, "EXAMPLE1.TXT"),
        ({"contain": "xample1"}, "EXAMPLE1.TXT"),
        ({"regex": "^exampl.*"}, "EXAMPLE1.TXT"),
    ],
    ids=["start", "end", "contain", "regex"],
)
def test_match_case_sensitive(condition, filename):
    rule = {"conditions": condition, "case_sensitive": True}
    file_obj = File(Path("/some/path"), filename, time.time(), 1000)
    assert FileMatcher([rule]).match(file_obj) is None
