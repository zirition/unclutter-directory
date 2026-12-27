from unittest.mock import patch

from unclutter_directory.commands.delete_unpacked_command import DeleteUnpackedCommand
from unclutter_directory.comparison.archive_directory_comparator import ComparisonResult
from unclutter_directory.config.delete_unpacked_config import DeleteUnpackedConfig


def _execute_with_pair(config, archive_path, dir_path, input_response=None):
    command = DeleteUnpackedCommand(config)
    result = ComparisonResult(
        archive_path=archive_path,
        directory_path=dir_path,
        archive_files=[("file.txt", b"content")],
        directory_files=[("file.txt", b"content")],
        identical=True,
        differences=[],
    )
    with (
        patch.object(
            command.comparator,
            "find_potential_duplicates",
            return_value=[(archive_path, dir_path)],
        ),
        patch.object(
            command.comparator,
            "compare_archive_and_directory",
            return_value=result,
        ),
        patch(
            "unclutter_directory.commands.delete_unpacked_command.shutil.rmtree"
        ) as mock_rmtree,
    ):
        if input_response is None:
            command.execute()
        else:
            with patch("builtins.input", return_value=input_response):
                command.execute()
    return mock_rmtree


def test_delete_unpacked_no_pairs(tmp_path, caplog):
    caplog.set_level("INFO")
    config = DeleteUnpackedConfig(target_dir=tmp_path, quiet=False)
    command = DeleteUnpackedCommand(config)

    command.execute()

    assert "No potential archive-directory duplicates found" in caplog.text


def test_delete_unpacked_never_delete_simulates(tmp_path, caplog):
    caplog.set_level("INFO")
    archive_path = tmp_path / "test.zip"
    dir_path = tmp_path / "test"
    config = DeleteUnpackedConfig(
        target_dir=tmp_path,
        never_delete=True,
        quiet=False,
    )

    mock_rmtree = _execute_with_pair(config, archive_path, dir_path)

    mock_rmtree.assert_not_called()
    expected_log = (
        "[DRY RUN] Would delete for directory 'test' (identical to 'test.zip')"
    )
    assert expected_log in caplog.text


def test_delete_unpacked_always_delete_deletes(tmp_path, caplog):
    caplog.set_level("INFO")
    archive_path = tmp_path / "test.zip"
    dir_path = tmp_path / "test"
    config = DeleteUnpackedConfig(
        target_dir=tmp_path,
        always_delete=True,
        quiet=False,
    )

    mock_rmtree = _execute_with_pair(config, archive_path, dir_path)

    mock_rmtree.assert_called_once_with(dir_path)
    assert "Structures are identical" in caplog.text


def test_delete_unpacked_interactive_confirms(tmp_path, caplog):
    caplog.set_level("INFO")
    archive_path = tmp_path / "test.zip"
    dir_path = tmp_path / "test"
    config = DeleteUnpackedConfig(target_dir=tmp_path, quiet=False)

    mock_rmtree = _execute_with_pair(config, archive_path, dir_path, input_response="y")

    mock_rmtree.assert_called_once_with(dir_path)


def test_delete_unpacked_interactive_skips(tmp_path, caplog):
    caplog.set_level("INFO")
    archive_path = tmp_path / "test.zip"
    dir_path = tmp_path / "test"
    config = DeleteUnpackedConfig(target_dir=tmp_path, quiet=False)

    mock_rmtree = _execute_with_pair(config, archive_path, dir_path, input_response="n")

    mock_rmtree.assert_not_called()
    assert "Skipping deletion of test" in caplog.text
