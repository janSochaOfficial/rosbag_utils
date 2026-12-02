"""Recursively finds ROS 2 bags and reads their path, duration, size, date and topics."""

import os
import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime

import yaml

from rosbag_util.bags.ignore_file import prune_ignored_subdirectories
from rosbag_util.caching.folder_cache import FolderCache
from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.settings import (
    BAG_METADATA_FILENAME,
    BAG_METADATA_ROOT_KEY,
    NANOSECONDS_PER_SECOND,
    SQLITE_BAG_EXTENSION,
)


class BagReadError(Exception):
    """Neither the metadata nor the storage files of a bag could be read."""


CACHE_KIND = "bag_search"
CACHED_RECORD_KEY = "record"
CACHED_ERROR_KEY = "error"

# ValueError covers UnicodeDecodeError from binary garbage;
# AttributeError/TypeError cover a YAML file that is not a mapping
BAG_READ_ERRORS = (
    OSError,
    KeyError,
    TypeError,
    ValueError,
    AttributeError,
    yaml.YAMLError,
    sqlite3.Error,
    BagReadError,
)


def calculate_directory_size_bytes(directory_path: str) -> int:
    total_bytes = 0
    for current_directory, subdirectories, filenames in os.walk(directory_path):
        prune_ignored_subdirectories(current_directory, subdirectories)
        for filename in filenames:
            file_path = os.path.join(current_directory, filename)
            if not os.path.islink(file_path):
                total_bytes += os.path.getsize(file_path)
    return total_bytes


def read_bag_from_metadata(bag_directory: str) -> BagRecord:
    metadata_path = os.path.join(bag_directory, BAG_METADATA_FILENAME)
    with open(metadata_path, encoding="utf-8") as metadata_file:
        metadata = yaml.safe_load(metadata_file)
    if not isinstance(metadata, dict) or BAG_METADATA_ROOT_KEY not in metadata:
        raise BagReadError(f"{BAG_METADATA_FILENAME} is empty or not rosbag2 metadata")
    bag_information = metadata[BAG_METADATA_ROOT_KEY]

    duration_nanoseconds = bag_information["duration"]["nanoseconds"]
    start_nanoseconds = bag_information["starting_time"]["nanoseconds_since_epoch"]
    topic_names = frozenset(
        entry["topic_metadata"]["name"]
        for entry in bag_information.get("topics_with_message_count", [])
    )
    return BagRecord(
        path=bag_directory,
        duration_seconds=duration_nanoseconds / NANOSECONDS_PER_SECOND,
        size_bytes=calculate_directory_size_bytes(bag_directory),
        start_time=datetime.fromtimestamp(start_nanoseconds / NANOSECONDS_PER_SECOND),
        topics=topic_names,
    )


def read_sqlite_summary(database_path: str) -> tuple[frozenset[str], int, int]:
    """Returns (topic names, first stamp ns, last stamp ns) of one .db3 file."""
    database_uri = f"file:{database_path}?mode=ro"
    with sqlite3.connect(database_uri, uri=True) as connection:
        topic_names = frozenset(row[0] for row in connection.execute("SELECT name FROM topics"))
        first_stamp, last_stamp = connection.execute(
            "SELECT MIN(timestamp), MAX(timestamp) FROM messages"
        ).fetchone()
    first_stamp = first_stamp or 0
    return topic_names, first_stamp, last_stamp or first_stamp


def read_bag_from_sqlite_files(
    bag_path: str, database_paths: list[str], size_bytes: int
) -> BagRecord:
    summaries = [read_sqlite_summary(database_path) for database_path in database_paths]
    first_stamp = min(summary[1] for summary in summaries)
    last_stamp = max(summary[2] for summary in summaries)
    return BagRecord(
        path=bag_path,
        duration_seconds=(last_stamp - first_stamp) / NANOSECONDS_PER_SECOND,
        size_bytes=size_bytes,
        start_time=datetime.fromtimestamp(first_stamp / NANOSECONDS_PER_SECOND),
        topics=frozenset().union(*(summary[0] for summary in summaries)),
    )


def read_bag_from_sqlite(database_path: str) -> BagRecord:
    """A loose .db3 file that has no metadata.yaml next to it."""
    return read_bag_from_sqlite_files(
        database_path, [database_path], os.path.getsize(database_path)
    )


def read_bag_directory(bag_directory: str) -> BagRecord:
    """Reads metadata.yaml; if it is damaged, falls back to the .db3 files in the folder."""
    try:
        return read_bag_from_metadata(bag_directory)
    except BAG_READ_ERRORS as metadata_error:
        database_paths = sorted(
            os.path.join(bag_directory, filename)
            for filename in os.listdir(bag_directory)
            if filename.endswith(SQLITE_BAG_EXTENSION)
        )
        if not database_paths:
            raise
        try:
            return read_bag_from_sqlite_files(
                bag_directory, database_paths, calculate_directory_size_bytes(bag_directory)
            )
        except BAG_READ_ERRORS as database_error:
            raise BagReadError(
                f"metadata.yaml unreadable ({metadata_error}); "
                f"database unreadable ({database_error})"
            ) from database_error


def find_bag_candidates(root_directory: str) -> Iterator[tuple[str, Callable[[str], BagRecord]]]:
    for current_directory, subdirectories, filenames in os.walk(root_directory):
        prune_ignored_subdirectories(current_directory, subdirectories)
        if BAG_METADATA_FILENAME in filenames:
            subdirectories.clear()  # a bag directory never contains nested bags
            yield current_directory, read_bag_directory
            continue
        for filename in filenames:
            if filename.endswith(SQLITE_BAG_EXTENSION):
                yield os.path.join(current_directory, filename), read_bag_from_sqlite


def index_bags(
    root_directory: str,
    report_progress: Callable[[int, str], None] = lambda count, path: None,
    cache: FolderCache | None = None,
) -> tuple[list[BagRecord], list[str], int]:
    """Returns (indexed bags sorted by date, human readable errors for unreadable bags,
    number of bags taken from the cache). Unreadable bags are cached too, with their error."""
    if cache is not None and cache.folder_unchanged:
        # nothing changed: not even the search for bags is needed
        results = {path: (data, True) for path, data in cache.all_data().items()}
    else:
        results = read_candidates(root_directory, report_progress, cache)

    indexed_bags: list[BagRecord] = []
    errors: list[str] = []
    cached_count = 0
    for candidate_path, (data, from_cache) in sorted(results.items()):
        cached_count += from_cache
        if CACHED_ERROR_KEY in data:
            errors.append(f"{candidate_path}: {data[CACHED_ERROR_KEY]}")
        else:
            indexed_bags.append(BagRecord.from_cache_data(candidate_path, data[CACHED_RECORD_KEY]))
    indexed_bags.sort(key=lambda bag: bag.start_time)
    return indexed_bags, errors, cached_count


def read_candidates(
    root_directory: str,
    report_progress: Callable[[int, str], None],
    cache: FolderCache | None,
) -> dict[str, tuple[dict, bool]]:
    """{bag path: (cache data, True if it came from the cache)} for every bag found."""
    results: dict[str, tuple[dict, bool]] = {}
    readable_count = 0
    for candidate_path, read_bag in find_bag_candidates(root_directory):
        data = cache.cached(candidate_path) if cache is not None else None
        from_cache = data is not None
        if data is None:
            data = read_cache_data(candidate_path, read_bag)
            if cache is not None:
                cache.remember(candidate_path, data)
        results[candidate_path] = (data, from_cache)
        readable_count += CACHED_ERROR_KEY not in data
        report_progress(readable_count, candidate_path)
    if cache is not None:
        for stale_path in set(cache.entries) - set(results):
            cache.forget(stale_path)  # bags that were deleted or moved away
    return results


def read_cache_data(candidate_path: str, read_bag: Callable[[str], BagRecord]) -> dict:
    try:
        return {CACHED_RECORD_KEY: read_bag(candidate_path).to_cache_data()}
    except BAG_READ_ERRORS as error:
        return {CACHED_ERROR_KEY: str(error)}
