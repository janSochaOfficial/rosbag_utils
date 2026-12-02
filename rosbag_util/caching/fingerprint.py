"""Checksums that tell whether the files of a folder or bag changed since they were cached.

Hashing the content of multi-gigabyte bags would take longer than reading them, so the checksum
covers each file's relative path, size and modification time instead (like make or rsync).
Adding, removing, renaming, resizing or rewriting any file changes it.
"""

import hashlib
import os

from rosbag_util.settings import CACHE_DIRECTORY

HASH_ALGORITHM = "sha256"
FIELD_SEPARATOR = "\0"
ENTRY_SEPARATOR = "\n"


def fingerprint_path(path: str) -> str:
    """Checksum of a file, or of every file at any depth below a folder.

    Raises OSError when the path does not exist.
    """
    digest = hashlib.new(HASH_ALGORITHM)
    if not os.path.isdir(path):
        add_file_entry(digest, "", os.stat(path))
        return digest.hexdigest()

    cache_directory = os.path.realpath(CACHE_DIRECTORY)
    for current_directory, subdirectories, filenames in os.walk(path):
        # our own cache changes on every run; it must not make the scanned folder look changed
        subdirectories[:] = sorted(
            name
            for name in subdirectories
            if os.path.realpath(os.path.join(current_directory, name)) != cache_directory
        )
        relative_directory = os.path.relpath(current_directory, path)
        for filename in sorted(filenames):
            try:
                file_status = os.lstat(os.path.join(current_directory, filename))
            except FileNotFoundError:
                continue  # deleted while scanning
            add_file_entry(digest, os.path.join(relative_directory, filename), file_status)
    return digest.hexdigest()


def add_file_entry(digest, relative_path: str, file_status: os.stat_result) -> None:
    entry = FIELD_SEPARATOR.join(
        (relative_path, str(file_status.st_size), str(file_status.st_mtime_ns))
    )
    digest.update((entry + ENTRY_SEPARATOR).encode("utf-8", errors="surrogateescape"))
