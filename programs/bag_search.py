#!/usr/bin/env python3
"""Index every ROS 2 bag under a folder and browse them with interactive filters."""

import argparse
import os
import sys

# programs/ is run directly, so make the project folder (holding rosbag_util/) importable
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIRECTORY)

from rosbag_util.filtering.bag_filter import build_bag_filter
from rosbag_util.indexing.bag_indexer import index_bags
from rosbag_util.tui.tui_app import run_browser

EXIT_CODE_BAD_ARGUMENT = 2
EXIT_CODE_NO_BAGS = 1


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="root folder scanned recursively for rosbags")
    return parser.parse_args()


def print_indexing_progress(indexed_count: int, current_path: str) -> None:
    sys.stderr.write(f"\r\033[KIndexed {indexed_count} bags... {current_path}")
    sys.stderr.flush()


def main() -> int:
    root_directory = os.path.abspath(parse_arguments().folder)
    if not os.path.isdir(root_directory):
        print(f"Not a directory: {root_directory}", file=sys.stderr)
        return EXIT_CODE_BAD_ARGUMENT

    bags, errors = index_bags(root_directory, print_indexing_progress)
    sys.stderr.write("\r\033[K")
    for error in errors:
        print(f"Skipped unreadable bag {error}", file=sys.stderr)
    if not bags:
        print(f"No rosbags found under {root_directory}", file=sys.stderr)
        return EXIT_CODE_NO_BAGS

    run_browser(bags, build_bag_filter(bags), root_directory)
    return 0


if __name__ == "__main__":
    sys.exit(main())
