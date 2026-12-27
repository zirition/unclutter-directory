"""
Archive Directory Comparator - Compares compressed files with their corresponding directories.
"""

import hashlib
import os
import stat
import unicodedata
from collections import Counter
from pathlib import Path

from ..commons import get_logger
from ..entities.compressed_archive import get_archive_manager
from ..entities.file import File
from .directory_analyzer import DirectoryAnalyzer

logger = get_logger()


class ComparisonResult:
    """Result of comparing an archive with its corresponding directory."""

    def __init__(
        self,
        archive_path: Path,
        directory_path: Path,
        identical: bool,
        archive_files: list[File],
        directory_files: list[File],
        differences: list[str] = None,
    ):
        self.archive_path = archive_path
        self.directory_path = directory_path
        self.identical = identical
        self.archive_files = archive_files
        self.directory_files = directory_files
        self.differences = differences or []

    def __str__(self) -> str:
        status = "IDENTICAL" if self.identical else "DIFFERENT"
        return f"Comparison: {self.archive_path} vs {self.directory_path} [{status}]"


class ArchiveDirectoryComparator:
    """
    Compares compressed archive files (ZIP, RAR, 7Z, GZ, TAR.GZ, TAR.BZ2, TAR.XZ) with their corresponding directories
    to determine if they contain identical file structures.
    """

    def __init__(self, include_hidden: bool = False):
        """
        Initialize comparator instance

        Args:
            include_hidden: Whether to include hidden files in comparison
        """
        self.include_hidden = include_hidden
        self.directory_analyzer = DirectoryAnalyzer(include_hidden=include_hidden)

    def _normalize_unicode(self, text: str) -> str:
        """
        Normalize unicode text to handle combining characters.

        Args:
            text: Text to normalize

        Returns:
            Normalized text using NFC (Canonical Decomposition, followed by Canonical Composition)
        """
        return unicodedata.normalize("NFC", text)

    def _get_verified_directory_files(self, directory_path: Path) -> list[File]:
        """Build a complete, local inventory or fail closed on ambiguous entries."""

        def raise_walk_error(error: OSError) -> None:
            raise error

        root_stat = directory_path.lstat()
        if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
            raise OSError(f"Path is not a real directory: {directory_path}")

        inventory = []
        for root, directories, filenames in os.walk(
            directory_path, onerror=raise_walk_error, followlinks=False
        ):
            root_path = Path(root)
            current_stat = root_path.lstat()
            if stat.S_ISLNK(current_stat.st_mode) or not stat.S_ISDIR(
                current_stat.st_mode
            ):
                raise OSError(f"Path is not a real directory: {root_path}")

            relative_root = root_path.relative_to(directory_path)
            if relative_root != Path("."):
                inventory.append(
                    File(
                        path=root_path.parent,
                        name=relative_root.as_posix() + "/",
                        date=current_stat.st_mtime,
                        size=0,
                    )
                )

            directory_names = set(directories)
            for entry_name in directories + filenames:
                entry_path = root_path / entry_name
                entry_stat = entry_path.lstat()
                mode = entry_stat.st_mode
                if stat.S_ISLNK(mode):
                    raise OSError(f"Directory contains a symlink: {entry_path}")
                if entry_name in directory_names and not stat.S_ISDIR(mode):
                    raise OSError(f"Directory entry is not a directory: {entry_path}")
                if entry_name not in directory_names and not stat.S_ISREG(mode):
                    raise OSError(f"File entry is not a regular file: {entry_path}")

                if entry_name not in directory_names:
                    relative_path = entry_path.relative_to(directory_path)
                    inventory.append(
                        File(
                            path=root_path,
                            name=relative_path.as_posix(),
                            date=entry_stat.st_mtime,
                            size=entry_stat.st_size,
                        )
                    )

        return inventory

    @staticmethod
    def _is_hidden_name(name: str) -> bool:
        return any(part.startswith(".") for part in name.rstrip("/").split("/"))

    def find_potential_duplicates(self, target_dir: Path) -> list[tuple[Path, Path]]:
        """
        Find potential archive-directory duplicates in target directory.

        Args:
            target_dir: Directory to scan for archives and corresponding directories

        Returns:
            List of tuples (archive_path, directory_path) where directory might be duplicate of archive
        """
        potential_duplicates = []

        try:
            # Walk through all files in target directory
            for root, _dirs, files in os.walk(target_dir):
                root_path = Path(root)

                for file_name in files:
                    file_path = root_path / file_name

                    try:
                        # Check if it's a supported archive file
                        archive_file = File.from_path(file_path)
                    except OSError as e:
                        logger.warning(f"Skipping unreadable file {file_path}: {e}")
                        continue

                    if get_archive_manager(archive_file):
                        # Extract directory name (remove extension)
                        dir_name = self.get_expected_dir_name(file_path)

                        # Check if corresponding directory exists
                        expected_dir_path = file_path.parent / dir_name
                        if expected_dir_path.exists() and expected_dir_path.is_dir():
                            potential_duplicates.append((file_path, expected_dir_path))

        except OSError as e:
            logger.error(f"Error scanning directory {target_dir}: {e}")

        logger.info(
            f"Found {len(potential_duplicates)} potential archive-directory pairs for comparison"
        )
        return potential_duplicates

    def _strip_directory_prefix(
        self, file: File, expected_dir_name: str
    ) -> File | None:
        """
        Strip the directory prefix from a file path if it matches the expected directory name.

        Args:
            file: File to process
            expected_dir_name: Expected directory name to strip

        Returns:
            File with stripped prefix, original file if no prefix matches, or None for root entries
        """
        normalized_name = self._normalize_unicode(file.name)
        had_dot_prefix = False
        while normalized_name.startswith("./"):
            normalized_name = normalized_name[2:]
            had_dot_prefix = True

        if normalized_name in ("", "."):
            return None

        expected_prefix = self._normalize_unicode(expected_dir_name) + "/"

        # Check if this is the root directory entry (should be filtered out)
        if normalized_name == expected_prefix:
            return None  # Signal to filter out this file

        # Check if file has the directory prefix
        if normalized_name.startswith(expected_prefix):
            stripped_name = normalized_name[len(expected_prefix) :]
            return File(
                path=file.path, name=stripped_name, date=file.date, size=file.size
            )

        if had_dot_prefix:
            return File(
                path=file.path, name=normalized_name, date=file.date, size=file.size
            )

        # No prefix to strip, return original file
        return file

    def compare_archive_and_directory(
        self, archive_path: Path, directory_path: Path
    ) -> ComparisonResult:
        """
        Compare an archive file with its corresponding directory.

        Args:
            archive_path: Path to the archive file
            directory_path: Path to the directory to compare

        Returns:
            ComparisonResult object with details of the comparison
        """
        try:
            # Get archive manager based on file type
            archive_manager = self._get_archive_manager(archive_path)
            if not archive_manager:
                return ComparisonResult(
                    archive_path,
                    directory_path,
                    False,
                    [],
                    [],
                    [f"Unsupported archive format: {archive_path.suffix}"],
                )

            # Get files from archive and directory
            archive_files = archive_manager.get_files(File.from_path(archive_path))
            try:
                all_directory_files = self._get_verified_directory_files(directory_path)
            except (OSError, ValueError) as error:
                return ComparisonResult(
                    archive_path,
                    directory_path,
                    False,
                    archive_files,
                    [],
                    [f"Directory contents could not be verified: {error}"],
                )
            directory_files = [
                file
                for file in all_directory_files
                if self.include_hidden or not self._is_hidden_name(file.name)
            ]

            # An unreadable archive is represented as an empty list by archive
            # readers.  Never treat that ambiguous result as safe to delete.
            if not archive_files:
                return ComparisonResult(
                    archive_path,
                    directory_path,
                    False,
                    [],
                    directory_files,
                    ["Archive contents could not be verified"],
                )

            # Extract and normalize the expected directory name from the archive filename
            expected_dir_name = self.get_expected_dir_name(archive_path)

            # Process archive files to normalize paths and strip directory prefix
            processed_archive_files = []
            raw_member_names = {}
            for file in archive_files:
                processed_file = self._strip_directory_prefix(file, expected_dir_name)
                if processed_file is not None:  # Filter out root directory entries
                    raw_member_names.setdefault(
                        self._normalize_unicode(processed_file.name), []
                    ).append(file.name)
                    processed_archive_files.append(processed_file)

            # Include explicit archive directories and all parent directories implied
            # by regular members. This makes an unlisted local empty directory visible
            # as an extra entry instead of silently accepting it.
            archive_directory_names = {
                self._normalize_unicode(file.name)
                for file in processed_archive_files
                if file.name.endswith("/")
            }
            implied_directories = {}
            for file in processed_archive_files:
                if file.name.endswith("/"):
                    continue
                parts = file.name.split("/")[:-1]
                for end in range(1, len(parts) + 1):
                    name = "/".join(parts[:end]) + "/"
                    normalized_name = self._normalize_unicode(name)
                    if normalized_name not in archive_directory_names:
                        implied_directories[normalized_name] = name
            for normalized_name, name in implied_directories.items():
                processed_archive_files.append(
                    File(
                        path=archive_path.parent,
                        name=name,
                        date=0,
                        size=0,
                    )
                )
                archive_directory_names.add(normalized_name)

            # Compare structures
            differences = self._compare_file_structures(
                processed_archive_files, directory_files
            )
            differences.extend(
                self._find_normalized_collisions(processed_archive_files, "archive")
            )
            differences.extend(
                self._find_normalized_collisions(directory_files, "directory")
            )

            if not differences:
                differences.extend(
                    self._compare_file_contents(
                        archive_manager,
                        File.from_path(archive_path),
                        processed_archive_files,
                        {
                            self._normalize_unicode(file.name): directory_path
                            / file.name
                            for file in directory_files
                            if not file.name.endswith("/")
                        },
                        raw_member_names,
                    )
                )

            # Hidden entries are intentionally omitted from the normal listing
            # unless requested, but they must never be silently deleted.
            visible_archive_paths = {
                self._normalize_unicode(file.name.rstrip("/"))
                for file in processed_archive_files
            }
            for local_file in all_directory_files:
                if self._is_hidden_name(local_file.name):
                    hidden_name = self._normalize_unicode(local_file.name.rstrip("/"))
                    if hidden_name not in visible_archive_paths:
                        differences.append(
                            f"Hidden entry not in archive: {hidden_name}"
                        )

            # Structures are identical if there are no differences
            identical = len(differences) == 0

            return ComparisonResult(
                archive_path,
                directory_path,
                identical,
                processed_archive_files,
                directory_files,
                differences,
            )

        except Exception as e:
            logger.error(f"Error comparing {archive_path} with {directory_path}: {e}")
            return ComparisonResult(
                archive_path,
                directory_path,
                False,
                [],
                [],
                [f"Comparison failed: {str(e)}"],
            )

    def _get_archive_manager(self, archive_path: Path):
        """
        Get the appropriate archive manager for a file.

        Uses Chain of Responsibility pattern to determine the correct archive manager
        based on the file extension.

        Args:
            archive_path: Path to archive file

        Returns:
            Archive manager instance or None if unsupported format
        """
        # Convert Path to File object for the new API
        archive_file = File.from_path(archive_path)
        return get_archive_manager(archive_file)

    @staticmethod
    def get_expected_dir_name(archive_path: Path) -> str:
        """Return the directory name associated with an archive."""
        name = archive_path.name
        for suffix in (".tar.gz", ".tar.bz2", ".tar.xz"):
            if len(name) > len(suffix) and name.lower().endswith(suffix):
                return name[: -len(suffix)]
        return archive_path.stem

    def _compare_file_structures(
        self, archive_files: list[File], directory_files: list[File]
    ) -> list[str]:
        """
        Compare file structures from archive and directory.

        Args:
            archive_files: Files from archive (with directory prefix stripped)
            directory_files: Files from directory

        Returns:
            List of differences found
        """
        differences = []

        # Create normalized mappings for efficient lookup
        normalized_archive_files = {
            self._normalize_unicode(file.name): file for file in archive_files
        }
        normalized_directory_files = {
            self._normalize_unicode(file.name): file for file in directory_files
        }

        # Create sets of normalized file paths for comparison
        archive_paths = set(normalized_archive_files.keys())
        directory_paths = set(normalized_directory_files.keys())

        # Find files that are in archive but not in directory
        missing_in_directory = archive_paths - directory_paths
        if missing_in_directory:
            differences.extend(
                [
                    f"Missing in directory: {path}"
                    for path in sorted(missing_in_directory)
                ]
            )

        # Find files that are in directory but not in archive
        extra_in_directory = directory_paths - archive_paths
        if extra_in_directory:
            differences.extend(
                [f"Extra in directory: {path}" for path in sorted(extra_in_directory)]
            )

        # Compare file sizes for common files
        common_files = archive_paths & directory_paths
        for normalized_path in common_files:
            archive_file = normalized_archive_files[normalized_path]
            directory_file = normalized_directory_files[normalized_path]

            # Compare sizes
            if archive_file.size != directory_file.size:
                differences.append(
                    f"Size mismatch for {normalized_path}: "
                    f"archive={archive_file.size}, directory={directory_file.size}"
                )

        return differences

    def _compare_file_contents(
        self,
        archive_manager,
        archive_file: File,
        archive_files: list[File],
        directory_inventory: dict[str, Path],
        raw_member_names: dict[str, list[str]],
    ) -> list[str]:
        differences = []
        archive_digests = archive_manager.get_file_digests(archive_file)
        if archive_digests is None:
            return ["Archive file contents could not be verified"]
        for archive_entry in archive_files:
            if archive_entry.name.endswith("/"):
                continue
            raw_names = raw_member_names.get(
                self._normalize_unicode(archive_entry.name), []
            )
            archive_digest = (
                archive_digests.get(raw_names[0]) if len(raw_names) == 1 else None
            )
            if archive_digest is None:
                differences.append(
                    f"Content could not be verified: {archive_entry.name}"
                )
                continue
            directory_file = directory_inventory.get(
                self._normalize_unicode(archive_entry.name)
            )
            try:
                if (
                    directory_file is None
                    or not directory_file.is_file()
                    or directory_file.is_symlink()
                ):
                    differences.append(
                        f"Content could not be verified: {archive_entry.name}"
                    )
                    continue
                digest = hashlib.sha256()
                with directory_file.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                directory_digest = digest.digest()
            except OSError:
                differences.append(f"Content could not be read: {archive_entry.name}")
                continue
            if archive_digest != directory_digest:
                differences.append(f"Content mismatch for {archive_entry.name}")
        return differences

    def _find_normalized_collisions(self, files: list[File], source: str) -> list[str]:
        normalized_names = [self._normalize_unicode(file.name) for file in files]
        collisions = {
            name for name, count in Counter(normalized_names).items() if count > 1
        }
        return [
            f"Ambiguous normalized {source} path: {name}" for name in sorted(collisions)
        ]

    def get_comparison_summary(self, results: list[ComparisonResult]) -> dict:
        """
        Generate summary statistics from comparison results.

        Args:
            results: List of comparison results

        Returns:
            Dictionary with summary statistics
        """
        total = len(results)
        identical = sum(1 for r in results if r.identical)
        different = total - identical

        return {
            "total_comparisons": total,
            "identical": identical,
            "different": different,
            "identical_percentage": (identical / total * 100) if total > 0 else 0,
        }
