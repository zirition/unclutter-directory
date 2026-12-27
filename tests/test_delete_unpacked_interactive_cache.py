import zipfile
from unittest.mock import patch

import pytest

from unclutter_directory.commands.delete_unpacked_command import DeleteUnpackedCommand
from unclutter_directory.config.delete_unpacked_config import DeleteUnpackedConfig


@pytest.mark.parametrize(
    ("response", "expect_exists"),
    [("a", False), ("never", True)],
    ids=["cache_all", "cache_never"],
)
def test_delete_unpacked_interactive_cache(tmp_path, response, expect_exists):
    archive1_path = tmp_path / "test1.zip"
    dir1_path = tmp_path / "test1"
    dir1_path.mkdir()
    (dir1_path / "file1.txt").write_text("content1")
    with zipfile.ZipFile(archive1_path, "w") as zf:
        zf.writestr("file1.txt", "content1")

    archive2_path = tmp_path / "test2.zip"
    dir2_path = tmp_path / "test2"
    dir2_path.mkdir()
    (dir2_path / "file2.txt").write_text("content2")
    with zipfile.ZipFile(archive2_path, "w") as zf:
        zf.writestr("file2.txt", "content2")

    config = DeleteUnpackedConfig(
        target_dir=tmp_path,
        always_delete=False,
        never_delete=False,
        include_hidden=False,
        quiet=True,
    )
    command = DeleteUnpackedCommand(config)
    input_calls = []

    def mock_input(prompt):
        input_calls.append(prompt)
        return response

    with patch("builtins.input", side_effect=mock_input):
        command.execute()

    assert len(input_calls) == 1
    assert dir1_path.exists() is expect_exists
    assert dir2_path.exists() is expect_exists
