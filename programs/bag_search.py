#!/usr/bin/env python3
"""Index every ROS 2 bag under a folder and browse them with interactive filters.

With --no-tui the filters come from the options below and the matching bags are printed
(one absolute path per line, ready for bag_motion.py --bag-list) instead of opening the UI.
Without --no-tui the same options prefill the UI.
"""

import argparse
import os
import sys

# programs/ is run directly, so make the project folder (holding rosbag_util/) importable
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIRECTORY)

from rosbag_util.caching.cache_arguments import CacheMode, add_cache_arguments, cache_mode
from rosbag_util.caching.folder_cache import FolderCache
from rosbag_util.filtering.bag_filter import build_bag_filter
from rosbag_util.filtering.filter_arguments import add_filter_arguments, apply_filter_arguments
from rosbag_util.indexing.bag_indexer import CACHE_KIND, index_bags
from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.tui.export_prompt import write_bag_paths
from rosbag_util.tui.tui_app import run_browser
from rosbag_util.tui.tui_render import format_bag_row, format_column_header
from rosbag_util.updates.update_check import notify_if_update_available

EXIT_CODE_BAD_ARGUMENT = 2
EXIT_CODE_NO_BAGS = 1
EXIT_CODE_NO_MATCHES = 1


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", help="root folder scanned recursively for rosbags")
    parser.add_argument(
        "--no-tui",
        action="store_true",
        help="apply the filter options and print the matching bags instead of opening the UI",
    )
    output_group = parser.add_argument_group("--no-tui output")
    output_group.add_argument(
        "--table",
        action="store_true",
        help="print date, duration, size, topic count and path instead of only paths",
    )
    output_group.add_argument(
        "--output",
        metavar="FILE",
        help="write the matching bag paths to FILE (like Ctrl+E) instead of printing them",
    )
    add_filter_arguments(parser)
    add_cache_arguments(parser)
    arguments = parser.parse_args()
    if not arguments.no_tui and (arguments.table or arguments.output):
        parser.error("--table and --output only apply together with --no-tui")
    return arguments


def print_indexing_progress(indexed_count: int, current_path: str) -> None:
    sys.stderr.write(f"\r\033[KIndexed {indexed_count} bags... {current_path}")
    sys.stderr.flush()


def ignore_indexing_progress(indexed_count: int, current_path: str) -> None:
    """Keeps redirected stderr (logs, scripts) free of progress line noise."""


def print_matching_bags(
    matching_bags: list[BagRecord], arguments: argparse.Namespace, root_directory: str
) -> None:
    if arguments.output:
        written_path = write_bag_paths(matching_bags, arguments.output)
        print(f"Wrote {len(matching_bags)} bag paths to {written_path}", file=sys.stderr)
    elif arguments.table:
        print(format_column_header())
        for bag in matching_bags:
            print(format_bag_row(bag, root_directory))
    else:
        for bag in matching_bags:
            print(os.path.abspath(bag.path))


def main() -> int:
    arguments = parse_arguments()
    root_directory = os.path.abspath(arguments.folder)
    if not os.path.isdir(root_directory):
        print(f"Not a directory: {root_directory}", file=sys.stderr)
        return EXIT_CODE_BAD_ARGUMENT

    show_progress = sys.stderr.isatty()
    report_progress = print_indexing_progress if show_progress else ignore_indexing_progress
    mode = cache_mode(arguments)
    if show_progress and mode is CacheMode.USE:
        sys.stderr.write("Checking cache...")
        sys.stderr.flush()
    cache = FolderCache(CACHE_KIND, root_directory, mode)
    bags, errors, cached_count = index_bags(root_directory, report_progress, cache)
    cache.save()
    if show_progress:
        sys.stderr.write("\r\033[K")
        if mode is CacheMode.USE:
            total_count = len(bags) + len(errors)
            print(f"{cached_count}/{total_count} bags from cache", file=sys.stderr)
    for error in errors:
        print(f"Skipped unreadable bag {error}", file=sys.stderr)
    if not bags:
        print(f"No rosbags found under {root_directory}", file=sys.stderr)
        return EXIT_CODE_NO_BAGS

    bag_filter = build_bag_filter(bags)
    for warning in apply_filter_arguments(bag_filter, arguments):
        print(f"Warning: {warning}", file=sys.stderr)

    if not arguments.no_tui:
        run_browser(bags, bag_filter, root_directory)
        return 0

    matching_bags = bag_filter.apply(bags)
    try:
        print_matching_bags(matching_bags, arguments, root_directory)
    except OSError as error:
        print(f"Export failed: {error}", file=sys.stderr)
        return EXIT_CODE_BAD_ARGUMENT
    print(f"{len(matching_bags)}/{len(bags)} bags match", file=sys.stderr)
    return 0 if matching_bags else EXIT_CODE_NO_MATCHES


if __name__ == "__main__":
    notify_if_update_available()
    sys.exit(main())
