import os
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from click.testing import CliRunner

from unclutter_directory import CompressStrategy, cli
from unclutter_directory.validation.rules_validator import RulesFileValidator


@pytest.mark.parametrize("command", ["delete-unpacked", "organize"])
@pytest.mark.parametrize("change", ["add", "overwrite"])
def test_cleanup_rechecks_contents_after_confirmation(
    tmp_path, monkeypatch, command, change
):
    directory = tmp_path / "project"
    directory.mkdir()
    original = directory / "notes"
    original.write_text("before")
    with ZipFile(tmp_path / "project.zip", "w") as archive:
        archive.write(original, "notes")
    args = [command, str(tmp_path)]
    if command == "organize":
        rules = tmp_path / "rules.yaml"
        rules.write_text(
            "- conditions: {end: .zip}\n  action: {type: move, target: out}\n  delete_unpacked_on_match: true\n"
        )
        args.append(str(rules))

    changed = directory / "new" if change == "add" else original

    def confirm(prompt):
        changed.write_text("edited")
        return "y"

    monkeypatch.setattr("builtins.input", confirm)
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert changed.read_text() == "edited"
    assert "Skipping deletion" in result.output


def test_organize_executes_only_validated_rules(tmp_path, monkeypatch):
    rules = tmp_path / "rules.yaml"
    rules.write_text("- conditions: {end: .tmp}\n  action: {type: delete}\n")
    keep = tmp_path / "keep.txt"
    remove = tmp_path / "remove.tmp"
    keep.touch()
    remove.touch()
    validate = RulesFileValidator.validate

    def replace_after_validation(self, config):
        errors = validate(self, config)
        rules.write_text("- action: {type: delete}\n")
        return errors

    monkeypatch.setattr(RulesFileValidator, "validate", replace_after_validation)
    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(rules), "--always-delete"]
    )
    assert result.exit_code == 0, result.output
    assert keep.exists()
    assert not remove.exists()


@pytest.mark.parametrize(
    ("extra", "key"), [("is_directroy: true", "is_directroy"), ("", "targte")]
)
def test_unknown_fields_stop_validation_and_execution(tmp_path, extra, key):
    rules = tmp_path / "rules.yaml"
    action = "type: delete" if extra else "type: delete, targte: out"
    rules.write_text(
        f"- conditions: {{start: apple}}\n  action: {{{action}}}\n  {extra}\n"
    )
    keep = tmp_path / "apple.txt"
    keep.touch()
    for args in (
        ["validate", str(rules)],
        ["organize", str(tmp_path), str(rules), "--always-delete"],
    ):
        result = CliRunner().invoke(cli, args)
        assert result.exit_code == 1, result.output
        assert key in result.output
        assert keep.exists()


@pytest.mark.parametrize("kind", ["broken", "file", "directory", "root"])
def test_compression_preserves_links_and_source(tmp_path, kind):
    source = tmp_path / "source"
    source.mkdir()
    (source / "keep").write_text("local")
    external = tmp_path / "external"
    external.write_text("outside")
    link = source / "link"
    if kind == "root":
        link = tmp_path / "alias"
        link.symlink_to(external)
    elif kind == "directory":
        target = tmp_path / "folder"
        target.mkdir()
        link.symlink_to(target, target_is_directory=True)
    else:
        link.symlink_to(external if kind == "file" else tmp_path / "missing")

    with pytest.raises(ValueError, match="symlink"):
        CompressStrategy(Mock()).execute(
            link if kind == "root" else source, tmp_path, "out"
        )
    assert link.is_symlink()
    assert external.read_text() == "outside"
    assert (source / "keep").read_text() == "local"
    assert not list((tmp_path / "out").glob("*.zip"))


def test_rules_symlink_protects_real_parent_and_link_parent(tmp_path):
    real = tmp_path / "config-real"
    aliases = tmp_path / "config-links"
    real.mkdir()
    aliases.mkdir()
    rules = real / "rules.yaml"
    rules.write_text(
        "- is_directory: true\n  conditions: {start: config}\n  action: {type: delete}\n"
    )
    link = aliases / "current.yaml"
    link.symlink_to(rules)
    other = tmp_path / "config-old"
    other.mkdir()
    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(link), "--always-delete"]
    )
    assert result.exit_code == 0, result.output
    assert link.is_symlink()
    assert rules.is_file()
    assert not other.exists()


def test_cleanup_after_move_preserves_directory_with_active_rules(tmp_path):
    directory = tmp_path / "project"
    directory.mkdir()
    rules = directory / "rules.yaml"
    rules.write_text(
        "- conditions: {end: .zip}\n"
        "  action: {type: move, target: out}\n"
        "  delete_unpacked_on_match: true\n"
    )
    link = tmp_path / "current.yaml"
    link.symlink_to(rules)
    with ZipFile(tmp_path / "project.zip", "w") as archive:
        archive.write(rules, rules.name)

    result = CliRunner().invoke(
        cli, ["organize", str(tmp_path), str(link), "--always-delete"]
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "out" / "project.zip").is_file()
    assert link.is_file()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="Requires POSIX FIFOs")
def test_compression_preserves_special_entries(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    fifo = source / "pipe"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="Unsupported entry"):
        CompressStrategy(Mock()).execute(source, tmp_path, "out")
    assert fifo.is_fifo()
    assert not (tmp_path / "out" / "source.zip").exists()
