"""One JSON cache file per scanned folder: a checksum of the whole folder plus one entry per bag.

    .cache/<kind>/<folder name>-<hash of folder path>.json
    {
      "version": 1,
      "folder": "/abs/folder",
      "checksum": "<fingerprint of every file below the folder>",
      "bags": {"/abs/folder/bag_a": {"checksum": "<fingerprint of bag_a>", "data": {...}}, ...}
    }

If the folder checksum still matches, every entry is used as is. If it doesn't (a bag was
added, removed or changed), each bag's own checksum decides whether its entry can be reused.
"""

import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
from typing import Any

from rosbag_util.caching.cache_arguments import CacheMode
from rosbag_util.caching.fingerprint import fingerprint_path
from rosbag_util.settings import CACHE_DIRECTORY

CACHE_FORMAT_VERSION = 1
CACHE_FILE_EXTENSION = ".json"
FOLDER_HASH_LENGTH = 12
UNSAFE_FILENAME_CHARACTERS = re.compile(r"[^A-Za-z0-9._-]")
ROOT_FOLDER_NAME = "root"
JSON_INDENT = 1
DEFAULT_FILE_MODE = 0o666

# a damaged cache file is treated as empty: these are the ways reading it can fail
CACHE_READ_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError)


def cache_file_path(kind: str, folder: str) -> str:
    folder_hash = hashlib.sha1(folder.encode("utf-8", errors="surrogateescape")).hexdigest()
    folder_name = UNSAFE_FILENAME_CHARACTERS.sub("_", os.path.basename(folder)) or ROOT_FOLDER_NAME
    filename = f"{folder_name}-{folder_hash[:FOLDER_HASH_LENGTH]}{CACHE_FILE_EXTENSION}"
    return os.path.join(CACHE_DIRECTORY, kind, filename)


def try_fingerprint(path: str) -> str | None:
    try:
        return fingerprint_path(path)
    except OSError:
        return None


class FolderCache:
    """Cached data of the bags in one folder. Call cached() before reading a bag, remember()
    after reading it and save() at the end; in CacheMode.OFF all three do nothing."""

    def __init__(self, kind: str, folder: str, mode: CacheMode):
        self.folder = os.path.abspath(folder)
        self.mode = mode
        self.path = cache_file_path(kind, self.folder)
        self.entries: dict[str, dict[str, Any]] = {}
        self.verified_paths: set[str] = set()  # entries known to match the files on disk
        self.pending_checksums: dict[str, str | None] = {}  # taken before a bag is read
        self.changed = False
        self.folder_checksum: str | None = None
        self.folder_unchanged = False
        if mode is CacheMode.OFF:
            return

        # taken before any bag is read, so a bag written meanwhile shows up as changed next time
        self.folder_checksum = try_fingerprint(self.folder)
        if mode is CacheMode.USE:
            stored_checksum = self.load()
            self.folder_unchanged = (
                self.folder_checksum is not None and stored_checksum == self.folder_checksum
            )
            if self.folder_unchanged:
                self.verified_paths = set(self.entries)
        # REFRESH starts empty, so the new file replaces the old one
        self.changed = not self.folder_unchanged

    # ------------------------------------------------------------------ reading
    def load(self) -> str | None:
        """Reads the cache file into self.entries and returns its folder checksum."""
        try:
            with open(self.path, encoding="utf-8") as cache_file:
                content = json.load(cache_file)
            if content["version"] != CACHE_FORMAT_VERSION or content["folder"] != self.folder:
                return None
            self.entries = {
                str(bag_path): {"checksum": str(entry["checksum"]), "data": entry["data"]}
                for bag_path, entry in content["bags"].items()
            }
            return str(content["checksum"])
        except FileNotFoundError:
            return None
        except CACHE_READ_ERRORS:
            self.entries = {}
            return None

    def all_data(self) -> dict[str, Any]:
        """Every entry's data by bag path. Only meaningful when folder_unchanged is True."""
        return {bag_path: entry["data"] for bag_path, entry in self.entries.items()}

    def cached(self, bag_path: str) -> Any | None:
        """The bag's cached data if its files are unchanged, otherwise None."""
        if self.mode is CacheMode.OFF:
            return None
        bag_path = os.path.abspath(bag_path)
        entry = self.entries.get(bag_path)
        if entry is not None and bag_path in self.verified_paths:
            return entry["data"]

        checksum = try_fingerprint(bag_path)
        self.pending_checksums[bag_path] = checksum
        if entry is not None and checksum is not None and entry["checksum"] == checksum:
            self.verified_paths.add(bag_path)
            return entry["data"]
        return None

    # ------------------------------------------------------------------ writing
    def remember(self, bag_path: str, data: Any) -> None:
        """Stores data read from the bag, under the checksum taken before it was read."""
        if self.mode is CacheMode.OFF:
            return
        bag_path = os.path.abspath(bag_path)
        if bag_path in self.pending_checksums:
            checksum = self.pending_checksums.pop(bag_path)
        else:
            checksum = self.entries.get(bag_path, {}).get("checksum") or try_fingerprint(bag_path)
        if checksum is None:
            return  # the bag vanished; nothing sensible to cache
        self.entries[bag_path] = {"checksum": checksum, "data": data}
        self.verified_paths.add(bag_path)
        self.changed = True

    def forget(self, bag_path: str) -> None:
        bag_path = os.path.abspath(bag_path)
        if self.entries.pop(bag_path, None) is not None:
            self.changed = True
        self.verified_paths.discard(bag_path)

    def save(self) -> None:
        """Writes the cache file if anything changed. Failure only prints a warning."""
        if self.mode is CacheMode.OFF or not self.changed or self.folder_checksum is None:
            return
        # the new folder checksum vouches for every entry, so check the ones this run didn't
        for bag_path in list(self.entries):
            if bag_path not in self.verified_paths:
                current_checksum = try_fingerprint(bag_path)
                if current_checksum != self.entries[bag_path]["checksum"]:
                    del self.entries[bag_path]

        content = {
            "version": CACHE_FORMAT_VERSION,
            "folder": self.folder,
            "checksum": self.folder_checksum,
            "bags": dict(sorted(self.entries.items())),
        }
        try:
            write_json_atomically(self.path, content)
        except (OSError, TypeError, ValueError) as error:
            print(f"Warning: could not write cache {self.path}: {error}", file=sys.stderr)
            return
        self.changed = False


def write_json_atomically(path: str, content: Any, indent: int = JSON_INDENT) -> None:
    write_text_atomically(path, json.dumps(content, indent=indent))


def current_umask() -> int:
    umask = os.umask(0)  # reading the umask means setting it; put it straight back
    os.umask(umask)
    return umask


def write_text_atomically(path: str, text: str) -> None:
    """Writes to a temporary file first, so an interrupted run never leaves half a file."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    file_descriptor, temporary_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as temporary_file:
            temporary_file.write(text)
        # mkstemp makes the file private (0600); give it the permissions a normal file would get
        os.chmod(temporary_path, DEFAULT_FILE_MODE & ~current_umask())
        os.replace(temporary_path, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary_path)
        raise
