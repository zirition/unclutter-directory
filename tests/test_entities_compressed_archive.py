import bz2
import gzip
import lzma
import tarfile
from pathlib import Path

import pytest

from unclutter_directory.entities.compressed_archive import (
    ArchiveHandlerChain,
    Bzip2Archive,
    Bzip2Handler,
    GzipArchive,
    GzipHandler,
    RarArchive,
    RarHandler,
    SevenZipArchive,
    SevenZipHandler,
    TarBz2Archive,
    TarBz2Handler,
    TarGzArchive,
    TarGzHandler,
    TarXzArchive,
    TarXzHandler,
    XzArchive,
    XzHandler,
    ZipArchive,
    ZipHandler,
    get_archive_manager,
)
from unclutter_directory.entities.file import File


@pytest.fixture
def sample_files():
    data_dir = Path("tests/data/archives")
    return {
        "zip": File(data_dir, "test.zip", None, None),
        "rar": File(data_dir, "test.rar", None, None),
        "7z": File(data_dir, "test.7z", None, None),
        "gz": File(data_dir, "test.gz", None, None),
        "tar_gz": File(data_dir, "test.tar.gz", None, None),
        "tgz": File(data_dir, "test.tgz", None, None),
        "tar_bz2": File(data_dir, "test.tar.bz2", None, None),
        "tbz2": File(data_dir, "test.tbz2", None, None),
        "tbz": File(data_dir, "test.tbz", None, None),
        "tar_xz": File(data_dir, "test.tar.xz", None, None),
        "txz": File(data_dir, "test.txz", None, None),
        "bz2": File(data_dir, "test.bz2", None, None),
        "bz": File(data_dir, "test.bz", None, None),
        "xz": File(data_dir, "test.xz", None, None),
    }


@pytest.mark.parametrize(
    ("file_key", "archive_class"),
    [
        ("zip", ZipArchive),
        ("rar", RarArchive),
        ("7z", SevenZipArchive),
    ],
    ids=["zip", "rar", "7z"],
)
def test_archive_get_files(sample_files, file_key, archive_class):
    files = archive_class().get_files(sample_files[file_key])

    assert len(files) == 2
    assert files[0].name == "file1.txt"
    assert files[1].name == "file2.txt"


@pytest.mark.parametrize(
    ("archive_class", "suffix", "writer"),
    [
        (GzipArchive, ".gz", gzip.open),
        (Bzip2Archive, ".bz2", bz2.BZ2File),
        (XzArchive, ".xz", lzma.open),
    ],
    ids=["gzip", "bzip2", "xz"],
)
def test_single_file_archive_get_files(tmp_path, archive_class, suffix, writer):
    archive_path = tmp_path / f"sample.iso{suffix}"
    content = b"hello world"
    with writer(archive_path, "wb") as stream:
        stream.write(content)

    files = archive_class().get_files(File(tmp_path, archive_path.name, None, None))

    assert len(files) == 1
    assert files[0].name == "sample.iso"
    assert files[0].size == len(content)


@pytest.mark.parametrize(
    ("archive_class", "suffix", "mode"),
    [
        (TarGzArchive, ".tar.gz", "w:gz"),
        (TarBz2Archive, ".tar.bz2", "w:bz2"),
        (TarXzArchive, ".tar.xz", "w:xz"),
    ],
    ids=["tar_gz", "tar_bz2", "tar_xz"],
)
def test_tar_archive_get_files(tmp_path, archive_class, suffix, mode):
    archive_path = tmp_path / f"sample{suffix}"
    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "subdir" / "file2.txt"
    file2.parent.mkdir()
    file1.write_text("hello")
    file2.write_text("world")

    with tarfile.open(archive_path, mode) as tarf:
        tarf.add(file1, arcname="file1.txt")
        tarf.add(file2, arcname="subdir/file2.txt")

    files = archive_class().get_files(File(tmp_path, archive_path.name, None, None))
    names = {f.name for f in files}
    assert "file1.txt" in names
    assert "subdir/file2.txt" in names


@pytest.mark.parametrize(
    ("handler_class", "expected_matching_keys"),
    [
        (ZipHandler, {"zip"}),
        (RarHandler, {"rar"}),
        (SevenZipHandler, {"7z"}),
        (GzipHandler, {"gz"}),
        (TarGzHandler, {"tar_gz", "tgz"}),
        (TarBz2Handler, {"tar_bz2", "tbz2", "tbz"}),
        (TarXzHandler, {"tar_xz", "txz"}),
        (Bzip2Handler, {"bz2", "bz"}),
        (XzHandler, {"xz"}),
    ],
    ids=[
        "zip_handler",
        "rar_handler",
        "seven_zip_handler",
        "gzip_handler",
        "tar_gz_handler",
        "tar_bz2_handler",
        "tar_xz_handler",
        "bzip2_handler",
        "xz_handler",
    ],
)
def test_handler_can_handle(sample_files, handler_class, expected_matching_keys):
    handler = handler_class()
    actual_matching_keys = {
        key for key, file_obj in sample_files.items() if handler.can_handle(file_obj)
    }
    assert actual_matching_keys == expected_matching_keys


@pytest.mark.parametrize(
    "file_key, expected_type",
    [
        ("zip", ZipArchive),
        ("7z", SevenZipArchive),
        ("gz", GzipArchive),
        ("tar_gz", TarGzArchive),
        ("tar_bz2", TarBz2Archive),
        ("tar_xz", TarXzArchive),
        ("bz2", Bzip2Archive),
        ("xz", XzArchive),
        ("unsupported", None),
    ],
    ids=["zip", "7z", "gz", "tar_gz", "tar_bz2", "tar_xz", "bz2", "xz", "unsupported"],
)
def test_archive_handler_chain(sample_files, tmp_path, file_key, expected_type):
    chain = ArchiveHandlerChain()
    if file_key == "unsupported":
        file_obj = File(tmp_path, "test.txt", None, None)
    else:
        file_obj = sample_files[file_key]
    archive = chain.get_archive_handler(file_obj)
    if expected_type is None:
        assert archive is None
    else:
        assert isinstance(archive, expected_type)


@pytest.mark.parametrize(
    "file_key, expected_type",
    [
        ("zip", ZipArchive),
        ("7z", SevenZipArchive),
        ("rar", RarArchive),
        ("gz", GzipArchive),
        ("tar_gz", TarGzArchive),
        ("tgz", TarGzArchive),
        ("tar_bz2", TarBz2Archive),
        ("tbz2", TarBz2Archive),
        ("tbz", TarBz2Archive),
        ("tar_xz", TarXzArchive),
        ("txz", TarXzArchive),
        ("bz2", Bzip2Archive),
        ("bz", Bzip2Archive),
        ("xz", XzArchive),
    ],
    ids=[
        "zip",
        "7z",
        "rar",
        "gz",
        "tar_gz",
        "tgz",
        "tar_bz2",
        "tbz2",
        "tbz",
        "tar_xz",
        "txz",
        "bz2",
        "bz",
        "xz",
    ],
)
def test_get_archive_manager(sample_files, file_key, expected_type):
    file_obj = sample_files[file_key]
    archive = get_archive_manager(file_obj)
    assert isinstance(archive, expected_type)
