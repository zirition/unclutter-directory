import logging
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from unclutter_directory.config.organize_config import OrganizeConfig
from unclutter_directory.execution.action_executor import ActionExecutor


def create_test_structure(temp_dir: Path, structure: list[str]):
    for item in structure:
        path = temp_dir / item
        if path.suffix:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        else:
            path.mkdir(parents=True)


def run_action(action, file_path, parent_path):
    return ActionExecutor(action).execute_action(
        file_path,
        parent_path,
        {"delete_unpacked_on_match": False},
        Mock(spec=OrganizeConfig),
    )


@pytest.fixture(autouse=True)
def temp_dir_setup(tmp_path):
    test_file = tmp_path / "test_file.txt"
    test_file.touch()
    return tmp_path, test_file


def test_move_basic(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "target"
    action = {"type": "move", "target": str(target)}

    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    moved_file = target / test_file.name
    assert moved_file.exists()
    assert not test_file.exists()


def test_move_with_conflict(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "target"
    target.mkdir()
    (target / test_file.name).touch()

    action = {"type": "move", "target": str(target)}
    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    moved_file = target / "test_file_1.txt"
    assert moved_file.exists()
    assert not test_file.exists()


def test_move_nested_directories(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "nested/target/directory"
    action = {"type": "move", "target": str(target)}

    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    assert (target / test_file.name).exists()


def test_delete_basic(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    action = {"type": "delete"}

    result = run_action(action, test_file, temp_dir)
    assert result is None

    assert not test_file.exists()


def test_compress_basic(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "compressed"
    action = {"type": "compress", "target": str(target)}

    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    zip_file = target / "test_file.zip"
    assert zip_file.exists()
    assert not test_file.exists()


def test_compress_with_conflict(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "compressed"
    target.mkdir()
    (target / "test_file.zip").touch()

    action = {"type": "compress", "target": str(target)}
    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    assert (target / "test_file_1.zip").exists()


def test_compress_content_validation(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "compressed"
    content = "Test content"
    test_file.write_text(content)

    result = run_action(
        {"type": "compress", "target": str(target)}, test_file, temp_dir
    )
    assert isinstance(result, Path)

    with zipfile.ZipFile(target / "test_file.zip") as z:
        with z.open(test_file.name) as f:
            assert f.read().decode() == content


def test_compress_forbidden_extensions(temp_dir_setup, caplog):
    temp_dir, _ = temp_dir_setup
    forbidden_files = [
        ".zip",
        ".rar",
        ".7z",
    ]
    caplog.set_level(logging.INFO)
    for ext in forbidden_files:
        file = temp_dir / f"test{ext}"
        file.touch()
        result = run_action(
            {"type": "compress", "target": str(temp_dir)}, file, temp_dir
        )
        assert result is None
        assert "Skipping compression for archive file" in caplog.text
        assert not (temp_dir / (file.name + ".zip")).exists()
        caplog.clear()


def test_compress_non_existent_directory(temp_dir_setup):
    temp_dir, test_file = temp_dir_setup
    target = temp_dir / "non/existent/directory"
    action = {"type": "compress", "target": str(target)}

    result = run_action(action, test_file, temp_dir)
    assert isinstance(result, Path)

    assert (target / "test_file.zip").exists()


def test_invalid_action(temp_dir_setup, caplog):
    temp_dir, test_file = temp_dir_setup
    test_cases = [
        {"type": "move"},
        {"type": "invalid"},
        {"type": "compress"},
        {},
    ]
    expected_log_messages = [
        "Missing target for move action",
        "Invalid action type",
        "Missing target for compress action",
        "Invalid action type",
    ]
    caplog.set_level(logging.WARNING)
    for action, expected_msg in zip(test_cases, expected_log_messages, strict=False):
        result = run_action(action, test_file, temp_dir)
        assert result is None
        assert expected_msg in caplog.text, (
            f"Expected message '{expected_msg}' not found in logs"
        )
        caplog.clear()


def test_move_error_handling(temp_dir_setup, mocker, caplog):
    temp_dir, test_file = temp_dir_setup
    mock_move = mocker.patch("shutil.move")
    mock_move.side_effect = Exception("Simulated error")
    action = {"type": "move", "target": str(temp_dir / "target")}

    result = run_action(action, test_file, temp_dir)
    assert result is None
    assert "Unexpected error processing" in caplog.text


def test_delete_error_handling(temp_dir_setup, monkeypatch, caplog):
    temp_dir, test_file = temp_dir_setup

    def mock_unlink(*args, **kwargs):
        raise Exception("Simulated error")

    monkeypatch.setattr(Path, "unlink", mock_unlink)
    result = run_action({"type": "delete"}, test_file, temp_dir)
    assert result is None
    assert "Error deleting " in caplog.text


def test_delete_directory(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "test_dir"
    create_test_structure(temp_dir, ["test_dir/file1.txt", "test_dir/subdir/file2.txt"])

    result = run_action({"type": "delete"}, test_dir, temp_dir)
    assert result is None
    assert not test_dir.exists()


def test_compress_directory(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "to_compress"
    create_test_structure(
        temp_dir, ["to_compress/file.txt", "to_compress/subdir/nested.txt"]
    )

    result = run_action({"type": "compress", "target": "archives"}, test_dir, temp_dir)
    assert isinstance(result, Path)

    zip_path = temp_dir / "archives" / "to_compress.zip"
    with zipfile.ZipFile(zip_path) as z:
        assert "to_compress/file.txt" in z.namelist()
        assert "to_compress/subdir/nested.txt" in z.namelist()
    assert not test_dir.exists()


def test_compress_directory_conflict(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    target = temp_dir / "archives"
    target.mkdir()
    (target / "test_dir.zip").touch()

    test_dir = temp_dir / "test_dir"
    test_dir.mkdir()

    result = run_action({"type": "compress", "target": "archives"}, test_dir, temp_dir)
    assert isinstance(result, Path)
    assert (target / "test_dir_1.zip").exists()


def test_move_directory(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "source"
    create_test_structure(temp_dir, ["source/data.txt"])

    result = run_action({"type": "move", "target": "dest"}, test_dir, temp_dir)
    assert isinstance(result, Path)

    moved = temp_dir / "dest" / "source"
    assert moved.exists()
    assert (moved / "data.txt").exists()
    assert not test_dir.exists()


def test_compress_directory_with_archives(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "mixed"
    create_test_structure(temp_dir, ["mixed/data.zip", "mixed/backup.rar"])

    result = run_action({"type": "compress", "target": "output"}, test_dir, temp_dir)
    assert isinstance(result, Path)

    with zipfile.ZipFile(temp_dir / "output" / "mixed.zip") as z:
        assert "mixed/data.zip" in z.namelist()


def test_directory_name_with_archive_extension(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "fake.zip"
    test_dir.mkdir()
    (test_dir / "file.txt").touch()

    result = run_action({"type": "compress", "target": "output"}, test_dir, temp_dir)
    assert isinstance(result, Path)
    assert (temp_dir / "output" / "fake.zip.zip").exists()


def test_empty_directory_compression(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "empty"
    test_dir.mkdir()

    result = run_action({"type": "compress", "target": "archives"}, test_dir, temp_dir)
    assert isinstance(result, Path)
    zip_path = temp_dir / "archives" / "empty.zip"
    assert zip_path.exists()


def test_compress_directory_with_empty_subdirectory(temp_dir_setup):
    temp_dir, _ = temp_dir_setup
    test_dir = temp_dir / "dir"
    create_test_structure(
        temp_dir,
        [
            "dir/empty/",
        ],
    )

    result = run_action({"type": "compress", "target": "output"}, test_dir, temp_dir)
    assert isinstance(result, Path)

    with zipfile.ZipFile(temp_dir / "output" / "dir.zip") as z:
        assert "dir/empty/" in z.namelist()


@pytest.mark.parametrize("target_kind", ["same", "child", "symlink"])
def test_compress_directory_rejects_target_inside_source(temp_dir_setup, target_kind):
    temp_dir, _ = temp_dir_setup
    source_dir = temp_dir / "source"
    source_dir.mkdir()
    (source_dir / "data.txt").write_text("content")

    if target_kind == "same":
        target = source_dir
    elif target_kind == "child":
        target = source_dir / "output"
    else:
        target = temp_dir / "source-alias"
        target.symlink_to(source_dir, target_is_directory=True)

    with patch(
        "unclutter_directory.execution.action_strategies.CompressStrategy._create_zip_archive"
    ) as create_archive:
        result = run_action(
            {"type": "compress", "target": str(target)}, source_dir, temp_dir
        )

    assert result is None
    create_archive.assert_not_called()
    assert source_dir.is_dir()
    assert (source_dir / "data.txt").read_text() == "content"
    assert not list(source_dir.glob("*.zip"))
    if target_kind == "child":
        assert not target.exists()


def test_compress_directory_rejects_case_variant_target_on_case_insensitive_fs(
    temp_dir_setup,
):
    temp_dir, _ = temp_dir_setup
    source_dir = temp_dir / "source"
    source_dir.mkdir()
    (source_dir / "data.txt").write_text("content")
    case_variant = temp_dir / "SOURCE"
    if not case_variant.exists() or not case_variant.samefile(source_dir):
        pytest.skip("test filesystem is case-sensitive")

    target = case_variant / "output"
    with patch(
        "unclutter_directory.execution.action_strategies.CompressStrategy._create_zip_archive"
    ) as create_archive:
        result = run_action(
            {"type": "compress", "target": str(target)}, source_dir, temp_dir
        )

    assert result is None
    create_archive.assert_not_called()
    assert source_dir.is_dir()
    assert not target.exists()
