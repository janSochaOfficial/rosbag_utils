"""Recursively finds ROS 2 bags and reads their path, duration, size, date and topics."""

import os
import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime

import yaml

from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.settings import (
    BAG_METADATA_FILENAME,
    BAG_METADATA_ROOT_KEY,
    NANOSECONDS_PER_SECOND,
    SQLITE_BAG_EXTENSION,
)


class BagReadError(Exception):
    """Neither the metadata nor the storage files of a bag could be read."""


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
    for current_directory, _, filenames in os.walk(directory_path):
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
) -> tuple[list[BagRecord], list[str]]:
    """Returns (indexed bags sorted by date, human readable errors for unreadable bags)."""
    indexed_bags: list[BagRecord] = []
    errors: list[str] = []
    for candidate_path, read_bag in find_bag_candidates(root_directory):
        try:
            indexed_bags.append(read_bag(candidate_path))
        except BAG_READ_ERRORS as error:
            errors.append(f"{candidate_path}: {error}")
        report_progress(len(indexed_bags), candidate_path)
    indexed_bags.sort(key=lambda bag: bag.start_time)
    return indexed_bags, errors
