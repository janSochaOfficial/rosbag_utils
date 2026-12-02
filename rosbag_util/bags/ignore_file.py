"""Folders holding a .bagsearch-ignore file are skipped when folders are scanned: bag_search does
not look for bags in them, and they count neither in the checksums nor in a bag's size.

Only folders found while scanning are skipped; a folder given on the command line is still read.
"""

import os

IGNORE_FILENAME = ".bagsearch-ignore"


def is_ignored_directory(directory_path):
    return os.path.isfile(os.path.join(directory_path, IGNORE_FILENAME))


def prune_ignored_subdirectories(current_directory, subdirectories):
    """For os.walk: removes the ignored folders from subdirectories in place, so they are not
    entered."""
    subdirectories[:] = [
        name
        for name in subdirectories
        if not is_ignored_directory(os.path.join(current_directory, name))
    ]


def create_ignore_file(directory_path, reason):
    with open(os.path.join(directory_path, IGNORE_FILENAME), "w", encoding="utf-8") as ignore_file:
        ignore_file.write(f"# {reason}\n")
