import os
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from click.testing import CliRunner

from unclutter_directory.cli import cli
from unclutter_directory.commands.delete_unpacked_command import DeleteUnpackedCommand
from unclutter_directory.commons.logging import get_logger, setup_logging
from unclutter_directory.commons.validations import validate_rules_file
from unclutter_directory.comparison.archive_directory_comparator import (
    ArchiveDirectoryComparator,
    ComparisonResult,
)
from unclutter_directory.comparison.directory_analyzer import DirectoryAnalyzer
from unclutter_directory.config.delete_unpacked_config import DeleteUnpackedConfig
from unclutter_directory.config.organize_config import OrganizeConfig
from unclutter_directory.entities.compressed_archive import (
    Bzip2Archive,
    GzipArchive,
    RarArchive,
    XzArchive,
    ZipArchive,
)
from unclutter_directory.entities.file import File
from unclutter_directory.execution.action_executor import ActionExecutor
from unclutter_directory.execution.action_strategies import CompressStrategy
from unclutter_directory.execution.confirmation import (
    AutomaticConfirmationHandler,
    InteractiveConfirmationHandler,
)
from unclutter_directory.validation.rules_validator import RulesFileValidator


def test_cli_validate_outputs_success_message(tmp_path):
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        "- name: test\n  conditions:\n    end: .tmp\n  action:\n    type: delete\n",
        encoding="utf-8",
    )
    runner = CliRunner()
    result = runner.invoke(cli, ["validate", str(rules_file)])
    assert result.exit_code == 0
    assert "is valid" in result.output


def test_setup_logging_updates_level_and_routes_streams(capsys):
    log = get_logger()
    setup_logging(quiet=False)
    log.info("visible info")
    log.error("visible error")
    captured = capsys.readouterr()
    assert "visible info" in captured.out
    assert "visible error" not in captured.out
    assert "visible error" in captured.err

    setup_logging(quiet=True)
    assert log.level >= 40  # logging.ERROR
    log.info("suppressed info")
    log.error("still visible error")
    captured = capsys.readouterr()
    assert "suppressed info" not in captured.out
    assert "still visible error" in captured.err

    # Restore non-quiet logging for subsequent tests
    setup_logging(quiet=False)


def test_delete_unpacked_deletion_error_reported_separately(tmp_path, caplog):
    caplog.set_level("INFO")
    archive_path = tmp_path / "sample.zip"
    dir_path = tmp_path / "sample"
    dir_path.mkdir()
    (dir_path / "a.txt").write_text("hello")
    with zipfile.ZipFile(archive_path, "w") as zf:
        zf.writestr("a.txt", "hello")

    config = DeleteUnpackedConfig(target_dir=tmp_path, always_delete=True, quiet=False)
    command = DeleteUnpackedCommand(config)

    result = ComparisonResult(
        archive_path=archive_path,
        directory_path=dir_path,
        identical=True,
        archive_files=[],
        directory_files=[],
        differences=[],
    )
    with (
        patch.object(
            command.comparator,
            "find_potential_duplicates",
            return_value=[(archive_path, dir_path)],
        ),
        patch.object(
            command.comparator, "compare_archive_and_directory", return_value=result
        ),
        patch(
            "unclutter_directory.commands.delete_unpacked_command.shutil.rmtree",
            side_effect=PermissionError("denied"),
        ),
    ):
        command.execute()

    assert "Error deleting sample" in caplog.text
    assert "Error comparing sample.zip" not in caplog.text
    assert "Identical structures: 1" in caplog.text


def test_delete_unpacked_config_nonexistent_single_error(tmp_path):
    missing = tmp_path / "does_not_exist"
    with pytest.raises(ValueError) as exc_info:
        DeleteUnpackedConfig(target_dir=missing)
    msg = str(exc_info.value)
    assert "does not exist" in msg
    assert "not a directory" not in msg


@pytest.mark.parametrize("bad_target", [0, False, []])
def test_validate_rules_rejects_falsy_non_string_target(bad_target):
    errors = validate_rules_file(
        [
            {
                "conditions": {"end": ".log"},
                "action": {"type": "delete", "target": bad_target},
            }
        ]
    )
    assert any("Target must be a string" in e for e in errors)


@pytest.mark.parametrize("bad_path", ["../escape", "sub/../escape", r"sub\..\escape"])
def test_validate_rules_rejects_path_traversal(bad_path):
    errors = validate_rules_file(
        [
            {
                "conditions": {"end": ".log"},
                "action": {"type": "move", "target": bad_path},
            }
        ]
    )
    assert any("suspicious patterns" in e for e in errors)


def test_find_potential_duplicates_skips_broken_symlink(tmp_path):
    broken = tmp_path / "broken.zip"
    broken.symlink_to(tmp_path / "nonexistent_target")

    archive_path = tmp_path / "good.zip"
    dir_path = tmp_path / "good"
    dir_path.mkdir()
    (dir_path / "f.txt").write_text("ok")
    with zipfile.ZipFile(archive_path, "w") as zf:
        zf.writestr("f.txt", "ok")

    comparator = ArchiveDirectoryComparator()
    pairs = comparator.find_potential_duplicates(tmp_path)
    assert pairs == [(archive_path, dir_path)]


def test_strip_directory_prefix_handles_dot_slash(tmp_path):
    comparator = ArchiveDirectoryComparator()
    f1 = File(tmp_path, "./archive/file.txt", 0, 5)
    stripped = comparator._strip_directory_prefix(f1, "archive")
    assert stripped is not None
    assert stripped.name == "file.txt"

    f2 = File(tmp_path, "./file.txt", 0, 5)
    stripped2 = comparator._strip_directory_prefix(f2, "archive")
    assert stripped2 is not None
    assert stripped2.name == "file.txt"

    f_root = File(tmp_path, "./", 0, 0)
    assert comparator._strip_directory_prefix(f_root, "archive") is None


def test_directory_analyzer_get_file_details_no_doubled_subdir(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    nested = sub / "item.txt"
    nested.write_text("abc")

    analyzer = DirectoryAnalyzer()
    details = analyzer.get_file_details(tmp_path)
    assert "sub/item.txt" in details
    assert Path(details["sub/item.txt"]["path"]) == nested


def test_zip_archive_duplicate_entries_and_missing_file(tmp_path):
    dup_zip = tmp_path / "dup.zip"
    with zipfile.ZipFile(dup_zip, "w") as zf:
        zf.writestr("same.txt", "first")
        zf.writestr("same.txt", "second_longer")

    archive = ZipArchive()
    files = archive.get_files(File.from_path(dup_zip))
    assert len(files) == 2
    assert {f.size for f in files} == {5, 13}

    # Missing file should be handled cleanly via OSError
    missing = File(tmp_path, "missing.zip", 0, 0)
    assert archive.get_files(missing) == []
    assert RarArchive().get_files(File(tmp_path, "missing.rar", 0, 0)) == []


def test_corrupt_single_file_archives_return_empty(tmp_path):
    corrupt_gz = tmp_path / "bad.gz"
    corrupt_gz.write_bytes(b"not a gzip")
    assert GzipArchive().get_files(File.from_path(corrupt_gz)) == []
    assert GzipArchive().get_file_digests(File.from_path(corrupt_gz)) is None

    truncated_gz = tmp_path / "truncated.gz"
    truncated_gz.write_bytes(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03" + b"\x00" * 10)
    assert GzipArchive().get_file_digests(File.from_path(truncated_gz)) is None

    corrupt_bz2 = tmp_path / "bad.bz2"
    corrupt_bz2.write_bytes(b"not a bzip2")
    assert Bzip2Archive().get_files(File.from_path(corrupt_bz2)) == []
    assert Bzip2Archive().get_file_digests(File.from_path(corrupt_bz2)) is None

    corrupt_xz = tmp_path / "bad.xz"
    corrupt_xz.write_bytes(b"not an xz")
    assert XzArchive().get_files(File.from_path(corrupt_xz)) == []
    assert XzArchive().get_file_digests(File.from_path(corrupt_xz)) is None


def test_file_date_underflow_clamps_to_1970_01_01():
    ts = File._normalize_date_tuple((1970, 1, 0, 0, 0, 0))
    assert ts == datetime(1970, 1, 1, 0, 0, 0).timestamp()


def test_file_from_path_empty_dir_uses_dir_mtime(tmp_path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    file_obj = File.from_path(empty_dir)
    assert file_obj.is_directory is True
    assert file_obj.date == empty_dir.stat().st_mtime
    assert file_obj.date > 0


def test_action_executor_raises_on_validation_error_when_requested(tmp_path):
    sample = tmp_path / "a.txt"
    sample.write_text("hi")
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file=None,
        dry_run=False,
        quiet=False,
        always_delete=False,
        never_delete=False,
        include_hidden=False,
    )

    with pytest.raises(ValueError, match="Invalid action type"):
        ActionExecutor({"type": "bogus"}).execute_action(
            sample, tmp_path, {}, config, raise_on_error=True
        )

    with pytest.raises(ValueError, match="Missing target"):
        ActionExecutor({"type": "move"}).execute_action(
            sample, tmp_path, {}, config, raise_on_error=True
        )


def test_compress_strategy_validate_relative_target_and_empty_dir_and_cleanup(tmp_path):
    strategy = CompressStrategy(Mock())

    # Relative target that is an existing file should fail validation
    blocking_file = tmp_path / "not_a_dir"
    blocking_file.write_text("x")
    src_file = tmp_path / "src.txt"
    src_file.write_text("hello")
    assert strategy.validate(src_file, "not_a_dir") is False

    # Empty root directory produces a ZIP with its root directory entry
    empty_dir = tmp_path / "empty_folder"
    empty_dir.mkdir()
    out_zip = strategy.execute(empty_dir, tmp_path, "out")
    assert out_zip is not None and out_zip.exists()
    with zipfile.ZipFile(out_zip, "r") as zf:
        assert "empty_folder/" in zf.namelist()

    # Partial ZIP is cleaned up if _create_zip_archive fails midway
    fail_src = tmp_path / "fail.txt"
    fail_src.write_text("data")

    def boom(source_path, target_path):
        target_path.write_bytes(b"partial")
        raise OSError("disk full")

    with patch.object(strategy, "_create_zip_archive", side_effect=boom):
        with pytest.raises(OSError, match="disk full"):
            strategy.execute(fail_src, tmp_path, "out")

    assert not (tmp_path / "out" / "fail.zip").exists()
    assert fail_src.exists()


def test_confirmation_handlers_treat_none_action_type_as_delete():
    auto_handler = AutomaticConfirmationHandler(always_confirm=False)
    assert (
        auto_handler.should_execute("ctx", "prompt {context}", action_type=None)
        is False
    )

    interactive = InteractiveConfirmationHandler()
    with patch("builtins.input", return_value="n") as mock_input:
        assert (
            interactive.should_execute("ctx", "prompt {context}", action_type=None)
            is False
        )
        mock_input.assert_called_once()


def test_rules_validator_uses_os_access(tmp_path):
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        "- name: r\n  conditions:\n    end: .tmp\n  action:\n    type: delete\n",
        encoding="utf-8",
    )
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file=str(rules_file),
        dry_run=False,
        quiet=False,
        always_delete=False,
        never_delete=False,
        include_hidden=False,
    )
    validator = RulesFileValidator()
    with patch("os.access", return_value=False) as mock_access:
        errors = validator.validate(config)
    mock_access.assert_called_once_with(rules_file, os.R_OK)
    assert any("not readable" in e for e in errors)
