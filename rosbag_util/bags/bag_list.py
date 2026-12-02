"""Bag paths from BAG_DIR arguments and --bag-list files (e.g. a bag_search export)."""

import os

from rosbag_util.settings import BAG_LIST_COMMENT_PREFIX


def read_bag_list(list_path):
    """One path per line; blank lines and comments are skipped, relative paths are resolved
    against the list file's folder. Raises OSError when the file cannot be read."""
    list_directory = os.path.dirname(os.path.abspath(list_path))
    with open(list_path, encoding="utf-8") as list_file:
        lines = [line.strip() for line in list_file]
    return [
        os.path.join(list_directory, os.path.expanduser(line))
        for line in lines
        if line and not line.startswith(BAG_LIST_COMMENT_PREFIX)
    ]


def collect_bag_paths(cli_bags, bag_list_paths):
    """CLI bags first, then each list file; duplicates dropped, order kept."""
    bag_paths = list(cli_bags)
    for list_path in bag_list_paths:
        bag_paths.extend(read_bag_list(list_path))
    return list(dict.fromkeys(os.path.normpath(path) for path in bag_paths))
