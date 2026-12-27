import logging
import zipfile
from pathlib import Path
from unittest.mock import Mock

import pytest

from unclutter_directory.config.organize_config import ExecutionMode, OrganizeConfig
from unclutter_directory.execution.unpacked_directory_cleaner import (
    UnpackedDirectoryCleaner,
)


class TestUnpackedDirectoryCleaner:
    @pytest.fixture
    def mock_config_always_delete(self):
        config = Mock(spec=OrganizeConfig)
        config.always_delete = True
        config.include_hidden = False
        config.rules_file_path = None
        config.never_delete = False
        config.execution_mode = ExecutionMode.AUTOMATIC
        return config

    @pytest.fixture
    def mock_config_dry_run(self):
        config = Mock(spec=OrganizeConfig)
        config.always_delete = False
        config.never_delete = True
        config.include_hidden = False
        config.rules_file_path = None
        config.execution_mode = ExecutionMode.DRY_RUN
        return config

    def setup_temp_files(
        self,
        temp_parent: Path,
        stem: str = "original",
        identical: bool = True,
        create_dir: bool = True,
    ):
        original_path = temp_parent / f"{stem}.zip"
        final_path = temp_parent / "final.zip"
        content = b"test content"
        with zipfile.ZipFile(original_path, "w") as z:
            z.writestr("test.txt", content)
        with zipfile.ZipFile(final_path, "w") as z:
            z.writestr("test.txt", content)

        expected_dir = temp_parent / stem
        if create_dir:
            expected_dir.mkdir()
            (expected_dir / "test.txt").write_bytes(content)
            if not identical:
                (expected_dir / "extra.txt").write_text("extra")

        return original_path, final_path, expected_dir

    def test_clean_success(self, mock_config_always_delete, caplog, tmp_path):
        caplog.set_level(logging.INFO)
        cleaner = UnpackedDirectoryCleaner(mock_config_always_delete)
        original_path, final_path, expected_dir = self.setup_temp_files(tmp_path)

        cleaner.clean(original_path, final_path)

        assert "Checking for unpacked directory to clean" in caplog.text
        assert "Comparing archive" in caplog.text
        assert "Archive and directory are identical" in caplog.text
        assert "Proceeding with deletion" in caplog.text
        assert "✅ Deleted duplicate directory" in caplog.text
        assert not expected_dir.exists()

    def test_clean_not_identical(self, mock_config_always_delete, caplog, tmp_path):
        caplog.set_level(logging.INFO)
        cleaner = UnpackedDirectoryCleaner(mock_config_always_delete)
        original_path, final_path, expected_dir = self.setup_temp_files(
            tmp_path, identical=False
        )

        cleaner.clean(original_path, final_path)

        assert "Archive and directory are not identical" in caplog.text
        assert "Extra in directory: extra.txt" in caplog.text
        assert expected_dir.exists()

    def test_clean_dir_not_found(self, mock_config_always_delete, caplog, tmp_path):
        caplog.set_level(logging.DEBUG)
        cleaner = UnpackedDirectoryCleaner(mock_config_always_delete)
        original_path, final_path, expected_dir = self.setup_temp_files(
            tmp_path, create_dir=False
        )

        cleaner.clean(original_path, final_path)

        assert "Checking for unpacked directory to clean" in caplog.text
        assert "Unpacked directory not found" in caplog.text
        assert not expected_dir.exists()

    def test_clean_dry_run(self, mock_config_dry_run, caplog, tmp_path):
        caplog.set_level(logging.INFO)
        cleaner = UnpackedDirectoryCleaner(mock_config_dry_run)
        original_path, final_path, expected_dir = self.setup_temp_files(tmp_path)

        cleaner.clean(original_path, final_path)

        assert "Checking for unpacked directory to clean" in caplog.text
        assert "Comparing archive" in caplog.text
        assert "Archive and directory are identical" in caplog.text
        assert "Deletion skipped for" in caplog.text
        assert expected_dir.exists()
