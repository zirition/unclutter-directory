"""Action strategy implementations."""

import shutil
import zipfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class ActionStrategy(ABC):
    """Abstract base class for action execution strategies."""

    def __init__(self, logger_instance: Any):
        self._logger = logger_instance

    @abstractmethod
    def execute(self, file_path: Path, parent_path: Path, target: str) -> Path | None:
        """Execute the action and return the resulting path, if any."""
        pass

    @abstractmethod
    def validate(self, file_path: Path, target: str) -> bool:
        """Return whether the action can run with the given parameters."""
        pass

    def _resolve_conflict(self, target_path: Path) -> Path:
        """Return a unique path by appending a numerical suffix when needed."""
        if not target_path.exists():
            return target_path

        base_name = target_path.stem
        suffix = 1
        while True:
            new_name = f"{base_name}_{suffix}{target_path.suffix}"
            new_path = target_path.with_name(new_name)
            if not new_path.exists():
                return new_path
            suffix += 1

    def _get_target_directory(self, target: str, parent_path: Path) -> Path:
        """Resolve target directory path from string specification."""
        target_path = Path(target)
        if target_path.is_absolute():
            return target_path
        return parent_path / target


class MoveStrategy(ActionStrategy):
    """Strategy for moving files and directories."""

    def validate(self, file_path: Path, target: str) -> bool:
        if not target or target.strip() == "":
            self._logger.warning("Missing target for move action")
            return False

        if not file_path.exists():
            self._logger.warning(f"Source path does not exist: {file_path}")
            return False

        return True

    def execute(self, file_path: Path, parent_path: Path, target: str) -> Path | None:
        try:
            target_dir = self._get_target_directory(target, parent_path)
            rel_path = file_path.relative_to(parent_path)
            target_path = target_dir / rel_path

            target_path = self._resolve_conflict(target_path)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            shutil.move(str(file_path), str(target_path))
            self._logger.info(f"Moved {file_path} to {target_path}")
            return target_path

        except Exception as e:
            self._logger.error(f"❌ Unexpected error processing {file_path}: {e}")
            raise


class DeleteStrategy(ActionStrategy):
    """Strategy for deleting files and directories."""

    def validate(self, file_path: Path, target: str) -> bool:
        if not file_path.exists():
            self._logger.warning(f"Path does not exist: {file_path}")
            return False

        return True

    def execute(self, file_path: Path, parent_path: Path, target: str) -> Path | None:
        try:
            if file_path.is_dir():
                shutil.rmtree(file_path)
                self._logger.info(f"Deleted directory: {file_path}")
            else:
                file_path.unlink()
                self._logger.info(f"Deleted file: {file_path}")
                return None

        except Exception as e:
            self._logger.error(f"❌ Error deleting {file_path}: {e}", exc_info=True)
            raise


class CompressStrategy(ActionStrategy):
    """Strategy for compressing files and directories into ZIP archives."""

    COMPRESSED_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"}

    def validate(self, file_path: Path, target: str) -> bool:
        if not target or target.strip() == "":
            self._logger.warning("Compress action requires non-empty target parameter")
            return False

        if not file_path.exists():
            self._logger.warning(f"Source path does not exist: {file_path}")
            return False

        if (
            file_path.is_file()
            and file_path.suffix.lower() in self.COMPRESSED_EXTENSIONS
        ):
            return True

        try:
            target_path = (
                Path(target)
                if Path(target).is_absolute()
                else file_path.parent / target
            )
            if target_path.exists() and not target_path.is_dir():
                self._logger.warning(f"Target is not a directory: {target_path}")
                return False
        except Exception as e:
            self._logger.warning(f"Invalid target path '{target}': {e}")
            return False

        return True

    def execute(self, file_path: Path, parent_path: Path, target: str) -> Path | None:
        if (
            file_path.is_file()
            and file_path.suffix.lower() in self.COMPRESSED_EXTENSIONS
        ):
            self._logger.info(f"Skipping compression for archive file: {file_path}")
            return None

        try:
            target_dir = self._get_target_directory(target, parent_path)
            if self._target_is_inside_source(file_path, target_dir):
                raise ValueError(
                    "Refusing to compress a directory into itself or one of its descendants: "
                    f"{file_path} -> {target_dir}"
                )
            target_dir.mkdir(parents=True, exist_ok=True)

            zip_name = (
                file_path.stem if file_path.is_file() else file_path.name
            ) + ".zip"
            target_path = target_dir / zip_name

            target_path = self._resolve_conflict(target_path)

            try:
                self._create_zip_archive(file_path, target_path)
            except Exception:
                target_path.unlink(missing_ok=True)
                raise

            if file_path.is_dir():
                shutil.rmtree(file_path)
            else:
                file_path.unlink()

            self._logger.info(f"Compressed {file_path} to {target_path}")
            return target_path

        except Exception as e:
            self._logger.error(f"❌ Error compressing {file_path}: {e}", exc_info=True)
            raise

    @staticmethod
    def _target_is_inside_source(source_path: Path, target_dir: Path) -> bool:
        """Return whether a directory compression target is inside its source tree."""
        if not source_path.is_dir():
            return False

        source_resolved = source_path.resolve()
        target_resolved = target_dir.resolve()
        if target_resolved.is_relative_to(source_resolved):
            return True

        # On case-insensitive filesystems, resolve() can retain the caller's
        # spelling, so compare existing ancestors by inode as well.
        current = target_resolved
        while True:
            try:
                if current.samefile(source_resolved):
                    return True
            except FileNotFoundError:
                pass
            if current == current.parent:
                break
            current = current.parent

        return False

    def _create_zip_archive(self, source_path: Path, target_path: Path) -> None:
        with zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            if source_path.is_dir():
                self._add_directory_to_zip(zipf, source_path)
            else:
                zipf.write(source_path, source_path.name)

    def _add_directory_to_zip(self, zipf: zipfile.ZipFile, source_path: Path) -> None:
        entries = list(source_path.rglob("*"))
        if not entries:
            zipf.writestr(f"{source_path.name}/", "")
            return

        for file_path in entries:
            if file_path.is_file():
                arcname = file_path.relative_to(source_path.parent)
                zipf.write(file_path, arcname)
            elif file_path.is_dir():
                if not list(file_path.iterdir()):
                    arcname = file_path.relative_to(source_path.parent)
                    zipf.writestr(str(arcname) + "/", "")
