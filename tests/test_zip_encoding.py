import zipfile

from unclutter_directory.entities.compressed_archive import ZipArchive
from unclutter_directory.entities.file import File


class _Cp437ZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        return self.filename.encode("cp437"), self.flag_bits


def test_zip_archive_with_non_utf8_encoding(tmp_path):
    archive_path = tmp_path / "legacy.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(_Cp437ZipInfo("café.txt"), "content")
        archive.writestr(_Cp437ZipInfo("résumé/"), "")
        archive.writestr(_Cp437ZipInfo("résumé/naïve.txt"), "subcontent")

    files = ZipArchive().get_files(File.from_path(archive_path))

    assert [f.name for f in files] == ["café.txt", "résumé/", "résumé/naïve.txt"]
    assert [f.size for f in files] == [7, 0, 10]
