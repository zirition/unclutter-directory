import tarfile
import textwrap
from unittest.mock import Mock, call, patch
from zipfile import ZipFile

import pytest
from click.testing import CliRunner

from unclutter_directory.cli import cli
from unclutter_directory.commands.organize_command import OrganizeCommand
from unclutter_directory.config.organize_config import OrganizeConfig
from unclutter_directory.factories.component_factory import ComponentFactory


@pytest.fixture
def mock_config(tmp_path):
    mock = Mock(spec=OrganizeConfig)
    mock.target_dir = tmp_path
    mock.rules_file_path = tmp_path / "rules.yaml"
    mock.rules_file_path.touch()
    mock.dry_run = False
    mock.quiet = False
    return mock


@pytest.fixture
def mock_factory():
    mock_matcher = Mock()
    mock_collector = Mock()
    mock_handler = Mock()
    mock_factory = Mock()
    mock_factory.create_file_matcher.return_value = mock_matcher
    mock_factory.create_file_collector.return_value = mock_collector
    mock_factory.create_confirmation_handler.return_value = mock_handler
    return mock_factory


@pytest.fixture
def mock_processor():
    return Mock()


def test_init(mock_config):
    command = OrganizeCommand(mock_config)

    assert command.config == mock_config
    assert isinstance(command.factory, ComponentFactory)


@patch("unclutter_directory.commands.organize_command.validate_organize_config")
@patch("unclutter_directory.commands.organize_command.sys.exit")
def test_validate_config_no_errors(mock_exit, mock_validate, mock_config):
    mock_validate.return_value = []

    command = OrganizeCommand(mock_config)
    command._validate_config()

    mock_validate.assert_called_once_with(mock_config)
    mock_exit.assert_not_called()


@patch("unclutter_directory.commands.organize_command.logger")
@patch("unclutter_directory.commands.organize_command.validate_organize_config")
@patch("unclutter_directory.commands.organize_command.sys.exit")
def test_validate_config_with_errors(
    mock_exit, mock_validate, mock_logger, mock_config
):
    mock_validate.return_value = ["Error 1", "Error 2"]

    command = OrganizeCommand(mock_config)
    command._validate_config()

    mock_validate.assert_called_once_with(mock_config)

    expected_calls = [
        call("Configuration validation failed:"),
        call("  • Error 1"),
        call("  • Error 2"),
    ]
    assert mock_logger.error.call_args_list == expected_calls
    mock_exit.assert_called_once_with(1)


@patch("unclutter_directory.commands.organize_command.logger")
@patch("unclutter_directory.commands.organize_command.FileProcessor")
@patch("unclutter_directory.commands.organize_command.ComponentFactory")
def test_process_files_no_files_found(
    mock_factory_cls, mock_processor_cls, mock_logger, mock_config, mock_factory
):
    mock_factory_cls.return_value = mock_factory
    mock_collector = mock_factory.create_file_collector.return_value
    mock_collector.collect.return_value = []

    command = OrganizeCommand(mock_config)
    command._process_files()

    mock_collector.collect.assert_called_once_with(mock_config.target_dir)
    mock_processor_cls.assert_not_called()
    mock_logger.info.assert_called_once_with("No files found to process")


@patch("unclutter_directory.commands.organize_command.logger")
@patch("unclutter_directory.commands.organize_command.FileProcessor")
@patch("unclutter_directory.commands.organize_command.ComponentFactory")
def test_process_files_successful_processing(
    mock_factory_cls,
    mock_processor_cls,
    mock_logger,
    mock_config,
    mock_factory,
    mock_processor,
):
    mock_factory_cls.return_value = mock_factory
    mock_processor_cls.return_value = mock_processor

    test_files = [
        mock_config.target_dir / "file1.txt",
        mock_config.target_dir / "file2.txt",
    ]
    mock_collector = mock_factory.create_file_collector.return_value
    mock_collector.collect.return_value = test_files

    test_stats = {
        "total_files": 2,
        "processed_files": 2,
        "skipped_files": 0,
        "errors": 0,
    }
    mock_processor.process_files.return_value = test_stats

    command = OrganizeCommand(mock_config)
    command._process_files()

    mock_factory.create_file_matcher.assert_called_once_with(mock_config)
    mock_factory.create_file_collector.assert_called_once_with(mock_config)

    mock_matcher = mock_factory.create_file_matcher.return_value
    mock_handler = mock_factory.create_confirmation_handler.return_value
    mock_processor_cls.assert_called_once_with(mock_matcher, mock_handler, mock_config)
    mock_processor.process_files.assert_called_once_with(
        test_files, mock_config.target_dir
    )
    assert mock_logger.info.called


@pytest.mark.parametrize(
    "dry_run, processed_files, errors, expected_info, expected_warning",
    [
        (
            True,
            8,
            0,
            [
                "Dry run completed: 8/10 files would be processed",
                "  • 2 files skipped",
            ],
            None,
        ),
        (
            False,
            7,
            1,
            [
                "Processing completed: 7/10 files processed",
                "  • 2 files skipped",
            ],
            "  • 1 files had errors during processing",
        ),
    ],
)
@patch("unclutter_directory.commands.organize_command.logger")
def test_log_processing_summary(
    mock_logger,
    mock_config,
    dry_run,
    processed_files,
    errors,
    expected_info,
    expected_warning,
):
    mock_config.dry_run = dry_run

    command = OrganizeCommand(mock_config)
    stats = {
        "total_files": 10,
        "processed_files": processed_files,
        "skipped_files": 2,
        "errors": errors,
    }

    command._log_processing_summary(stats)

    assert mock_logger.info.call_args_list == [call(msg) for msg in expected_info]
    if expected_warning is not None:
        mock_logger.warning.assert_called_once_with(expected_warning)
    else:
        mock_logger.warning.assert_not_called()


@patch("unclutter_directory.commands.organize_command.logger")
@patch("unclutter_directory.commands.organize_command.setup_logging")
def test_execute_keyboard_interrupt(mock_setup_logging, mock_logger, mock_config):
    command = OrganizeCommand(mock_config)

    with patch.object(command, "_validate_config", side_effect=KeyboardInterrupt()):
        assert command.execute() == 130

    mock_setup_logging.assert_called_once_with(mock_config.quiet)
    mock_logger.info.assert_called_once_with("\nOperation cancelled by user")


@patch("unclutter_directory.commands.organize_command.logger")
@patch("unclutter_directory.commands.organize_command.setup_logging")
def test_execute_generic_exception(mock_setup_logging, mock_logger, mock_config):
    command = OrganizeCommand(mock_config)

    test_exception = ValueError("Test error")
    with patch.object(command, "_validate_config", side_effect=test_exception):
        with pytest.raises(ValueError):
            command.execute()

    mock_setup_logging.assert_called_once_with(mock_config.quiet)
    mock_logger.error.assert_called_once_with(
        f"Unexpected error during organize operation: {test_exception}"
    )


def test_organize_never_delete_preserves_files_and_still_moves_archives(tmp_path):
    log_file = tmp_path / "example.log"
    log_file.write_text("keep this log")
    unpacked_dir = tmp_path / "example"
    unpacked_dir.mkdir()
    (unpacked_dir / "file.txt").write_text("keep this copy")
    archive_path = tmp_path / "example.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.write(unpacked_dir / "file.txt", "file.txt")

    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        textwrap.dedent("""\
            - conditions: {end: .log}
              action: {type: delete}
            - conditions: {end: .zip}
              action: {type: move, target: archives}
              delete_unpacked_on_match: true
            """)
    )

    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(rules_file), "--never-delete"]
    )

    assert result.exit_code == 0, result.output
    assert log_file.read_text() == "keep this log"
    assert (unpacked_dir / "file.txt").read_text() == "keep this copy"
    assert (tmp_path / "archives" / "example.zip").is_file()
    assert not archive_path.exists()


def test_organize_does_not_process_relative_rules_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        textwrap.dedent("""\
            - conditions: {end: .yaml}
              action: {type: delete}
            """)
    )

    result = CliRunner().invoke(cli, [str(tmp_path), "rules.yaml", "--always-delete"])

    assert result.exit_code == 0, result.output
    assert rules_file.exists()


def test_organize_does_not_process_case_alias_of_rules_file(tmp_path):
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        textwrap.dedent("""\
            - conditions: {end: .yaml}
              action: {type: delete}
            """)
    )
    case_alias = tmp_path / "RULES.yaml"
    if not case_alias.exists():
        pytest.skip("filesystem is case-sensitive")

    result = CliRunner().invoke(
        cli, [str(tmp_path), str(case_alias), "--always-delete"]
    )

    assert result.exit_code == 0, result.output
    assert rules_file.exists()


def test_organize_preserves_directory_containing_rules_file(tmp_path):
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    rules_file = rules_dir / "rules.yaml"
    rules_file.write_text(
        textwrap.dedent("""\
            - is_directory: true
              conditions: {start: rules}
              action: {type: delete}
            """)
    )

    result = CliRunner().invoke(
        cli, [str(tmp_path), str(rules_file), "--always-delete"]
    )

    assert result.exit_code == 0, result.output
    assert rules_dir.is_dir()
    assert rules_file.is_file()


@pytest.mark.parametrize(
    ("answer", "keep_directories"), [("a", False), ("never", True)]
)
def test_organize_reuses_tar_cleanup_confirmation(tmp_path, answer, keep_directories):
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        "- conditions: {end: .tar.gz}\n"
        "  action: {type: move, target: archives}\n"
        "  delete_unpacked_on_match: true\n"
    )
    for name in ("first", "second"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "file.txt").write_text(name)
        with tarfile.open(tmp_path / f"{name}.tar.gz", "w:gz") as archive:
            archive.add(directory, arcname=name)

    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(rules)], input=f"{answer}\n"
    )

    assert result.exit_code == 0, result.output
    assert result.output.count("Delete duplicate directory") == 1
    for name in ("first", "second"):
        assert (tmp_path / "archives" / f"{name}.tar.gz").is_file()
        assert (tmp_path / name).exists() is keep_directories


def test_organize_counts_failed_action_separately_from_successful_delete(
    tmp_path, caplog
):
    (tmp_path / "failed.txt").touch()
    (tmp_path / "deleted.log").touch()
    (tmp_path / "blocked").touch()
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        "- conditions: {end: .txt}\n"
        "  action: {type: move, target: blocked}\n"
        "- conditions: {end: .log}\n"
        "  action: {type: delete}\n"
    )
    caplog.set_level("INFO")

    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(rules), "--always-delete"]
    )

    assert result.exit_code == 1, result.output
    assert "Processing completed: 1/3 files processed" in caplog.text
    assert "1 files had errors during processing" in caplog.text
    assert (tmp_path / "failed.txt").is_file()
    assert not (tmp_path / "deleted.log").exists()


@pytest.mark.parametrize(
    ("dry_run", "always_delete", "expect_moved", "expect_deleted", "expect_clean_log"),
    [
        (False, True, True, True, True),
        (True, False, False, False, False),
    ],
    ids=["always_delete", "dry_run"],
)
def test_organize_with_delete_unpacked(
    tmp_path,
    caplog,
    dry_run,
    always_delete,
    expect_moved,
    expect_deleted,
    expect_clean_log,
):
    caplog.set_level(0)
    unpacked_dir = tmp_path / "test"
    unpacked_dir.mkdir()
    (unpacked_dir / "file1.txt").write_text("content")
    (unpacked_dir / "file2.txt").write_text("content")

    zip_path = tmp_path / "test.zip"
    with ZipFile(zip_path, "w") as z:
        for f in unpacked_dir.iterdir():
            z.write(str(f), f.name)

    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        textwrap.dedent("""\
            - name: "Test rule"
              conditions:
                end: ".zip"
              action:
                type: move
                target: "archives"
              delete_unpacked_on_match: true
            """)
    )
    config = OrganizeConfig(
        target_dir=tmp_path,
        rules_file=str(rules_file),
        dry_run=dry_run,
        always_delete=always_delete,
        quiet=False,
        never_delete=False,
        include_hidden=False,
    )

    OrganizeCommand(config).execute()

    expected_zip = tmp_path / "archives" / "test.zip"
    if expect_moved:
        assert expected_zip.exists()
        assert not zip_path.exists()
    else:
        assert zip_path.exists()
        assert not expected_zip.exists()

    if expect_deleted:
        assert not unpacked_dir.exists()
    else:
        assert unpacked_dir.exists()

    if expect_clean_log:
        assert "Cleaning unpacked directory for preexisting archive" in caplog.text
    else:
        assert "[DRY RUN] Would move for" in caplog.text
        assert "Cleaning unpacked directory" not in caplog.text


def test_only_action_failed_in_quiet_mode(tmp_path):
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        "- conditions: {end: .txt}\n  action: {type: compress, target: blocked}\n"
    )
    (tmp_path / "blocked").touch()
    source = tmp_path / "source.txt"
    source.write_text("original")
    result = CliRunner().invoke(cli, ["organize", str(tmp_path), str(rules), "--quiet"])
    assert result.exit_code == 1, result.output
    assert source.read_text() == "original"
    assert "blocked" in result.output


def test_preview_matches_real_compression_and_delete_skips(tmp_path):
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        "- conditions: {end: .log}\n  action: {type: delete}\n"
        "- conditions: {start: item}\n  action: {type: compress, target: out}\n"
    )
    for name in ["item.ZIP", "item.txt", "item.log"]:
        (tmp_path / name).write_text("data")
    args = ["organize", str(tmp_path), str(rules), "--never-delete"]
    preview = CliRunner().invoke(cli, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert "1/3 files would be processed" in preview.output
    assert "Would delete" not in preview.output
    assert preview.output.count("Would compress") == 1
    assert not (tmp_path / "out").exists()
    assert (tmp_path / "item.txt").exists()
    real = CliRunner().invoke(cli, args)
    assert real.exit_code == 0, real.output
    assert "1/3 files processed" in real.output
    assert (tmp_path / "out/item.zip").exists()
    assert (tmp_path / "item.ZIP").exists()
    assert (tmp_path / "item.log").exists()


@pytest.mark.parametrize("command", ["organize", "delete-unpacked"])
def test_failed_duplicate_removal_returns_error(tmp_path, command):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "data").write_text("contents")
    with ZipFile(tmp_path / "project.zip", "w") as archive:
        archive.writestr("data", "contents")
    args = [command, str(tmp_path), "--always-delete"]
    if command == "organize":
        (tmp_path / ".unclutter_rules.yaml").write_text(
            "- conditions: {end: .zip}\n  action: {type: move, target: out}\n"
            "  delete_unpacked_on_match: true\n"
        )
    with patch("shutil.rmtree", side_effect=PermissionError("denied")):
        result = CliRunner().invoke(cli, args)
    assert result.exit_code == 1, result.output
    assert "denied" in result.output
    assert folder.is_dir()


def test_already_cleaned_folder_is_not_an_error(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "data").write_text("contents")
    source = tmp_path / "project.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("data", "contents")
    (tmp_path / ".unclutter_rules.yaml").write_text(
        "- conditions: {end: .zip}\n  action: {type: move, target: out}\n"
        "  delete_unpacked_on_match: true\n"
    )
    with patch(
        "unclutter_directory.file_operations.file_collector.FileCollector.collect",
        return_value=[source, folder],
    ):
        result = CliRunner().invoke(cli, ["organize", str(tmp_path), "--always-delete"])
    assert result.exit_code == 0, result.output
    assert not folder.exists()
    assert "Error processing" not in result.output


def test_preview_does_not_skip_directory_with_archive_suffix(tmp_path):
    folder = tmp_path / "folder.zip"
    folder.mkdir()
    (tmp_path / ".unclutter_rules.yaml").write_text(
        "- is_directory: true\n  conditions: {end: .zip}\n"
        "  action: {type: compress, target: out}\n"
    )
    result = CliRunner().invoke(cli, ["organize", str(tmp_path), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "Would compress" in result.output
    assert folder.is_dir()
    assert not (tmp_path / "out").exists()
