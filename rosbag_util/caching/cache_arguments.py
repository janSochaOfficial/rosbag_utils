"""The --ignore-cache / --no-cache command line options shared by bag_search and bag_motion."""

import argparse
import enum


class CacheMode(enum.Enum):
    USE = "use"  # reuse valid cached entries, then update the cache
    REFRESH = "refresh"  # --ignore-cache: read every bag again and write a new cache
    OFF = "off"  # --no-cache: read every bag again and leave the cache untouched


def add_cache_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("cache (stored in the project's .cache folder)")
    exclusive = group.add_mutually_exclusive_group()
    exclusive.add_argument(
        "--ignore-cache",
        action="store_true",
        help="ignore cached results, read every bag again and write a fresh cache",
    )
    exclusive.add_argument(
        "--no-cache",
        action="store_true",
        help="like --ignore-cache, but do not write the cache either",
    )


def cache_mode(arguments: argparse.Namespace) -> CacheMode:
    if arguments.no_cache:
        return CacheMode.OFF
    if arguments.ignore_cache:
        return CacheMode.REFRESH
    return CacheMode.USE
