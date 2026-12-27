"""File matching against rule conditions."""

import re
import time

from ..commons.parsers import parse_size, parse_time
from ..entities.compressed_archive import CompressedArchive, get_archive_manager
from ..entities.file import File


class FileMatcher:
    def __init__(self, rules: list[dict]):
        self.rules = rules

    def match(self, file: File) -> dict | None:
        """Return the first rule matching the file, or None."""
        archive_manager = self._get_archive_manager(file)

        for rule in self.rules:
            case_sensitive = rule.get("case_sensitive", False)
            is_directory_rule = rule.get("is_directory", False)

            if file.is_directory != is_directory_rule:
                continue

            if self._file_matches_conditions(
                file, rule.get("conditions", {}), case_sensitive
            ):
                return rule

            if rule.get("check_archive", False) and archive_manager is not None:
                for archived_file in archive_manager.get_files(file):
                    if self._file_matches_conditions(
                        archived_file, rule.get("conditions", {}), case_sensitive
                    ):
                        return rule
        return None

    def _get_archive_manager(self, file: File) -> CompressedArchive:
        """Get the archive manager appropriate for the file format, if any."""
        return get_archive_manager(file)

    def _file_matches_conditions(
        self, file: File, conditions: dict, case_sensitive: bool
    ) -> bool:
        """Return whether the file satisfies every configured condition."""
        name = file.name
        search_name = name if case_sensitive else name.lower()

        def value(key: str) -> str:
            condition = conditions[key]
            return condition if case_sensitive else condition.lower()

        if "start" in conditions and not search_name.startswith(value("start")):
            return False
        if "end" in conditions and not search_name.endswith(value("end")):
            return False
        if "contain" in conditions and value("contain") not in search_name:
            return False
        if "regex" in conditions and not re.match(
            conditions["regex"], name, 0 if case_sensitive else re.IGNORECASE
        ):
            return False

        size = file.size
        if "larger" in conditions and size <= parse_size(conditions["larger"]):
            return False
        if "smaller" in conditions and size >= parse_size(conditions["smaller"]):
            return False

        age_seconds = max(0, time.time() - file.date)
        if "older" in conditions and age_seconds < parse_time(conditions["older"]):
            return False
        if "newer" in conditions and age_seconds > parse_time(conditions["newer"]):
            return False

        return True
