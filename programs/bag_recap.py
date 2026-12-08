#!/usr/bin/env python3
"""Writes a recap (recap.json and a short recap.md) into each bag folder. Needs ROS 2 sourced.

    source /opt/ros/jazzy/setup.bash
    python3 bag_recap.py [BAG_DIR ...] [--bag-list FILE] [--topic /odom] [--skip SECONDS]
                         [--force] [--segments] [--markdown-only] [--markdown-topic TOPIC ...]
                         [--markers-launch FILE [--launch-arg NAME:=VALUE ...]
                          [--launch-ready REGEX] [--keep-generated-markers]]

Bags are given like in bag_motion.py: BAG_DIR arguments and/or --bag-list files.

The recap holds two sections, with times in seconds from the bag start:
    motion   the path from the odometry topic as timed segments: straight (speed, distance),
             curve (turn radius, speed, distance), static_turn (angular speed, total angle), stop
    markers  every visualization marker: when it was visible, and its content (type, frame,
             colour, position, text)

--markers-launch runs a launch file (e.g. a detector) on a replay of each bag, with sim time,
records the markers it publishes into <bag>/markers_bag/ and recaps them with the bag's own
markers. The markers bag is deleted afterwards unless --keep-generated-markers is given. Source
the workspace the launch file needs first.

--markdown-only renders recap.md again from the recap.json already in each bag folder, e.g.
after changing the markdown_* settings. The bag is not read and recap.json is not changed.

A recap that is already up to date (same bag files, settings and recap version) is not
rewritten unless --force is given. The output file name and the thresholds are in
config/bag_recap.yaml.
"""

import argparse
import dataclasses
import os
import sys

# programs/ is run directly, so make the project folder (holding rosbag_util/) importable
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIRECTORY)

from rosbag_util.bags.bag_list import collect_bag_paths
from rosbag_util.marker_launch.launch_spec import (
    add_markers_launch_arguments,
    markers_launch_from_arguments,
)
from rosbag_util.marker_launch.marker_generation import (
    discard_generated_markers,
    generate_markers,
    generated_bag_path,
)
from rosbag_util.recap.markdown_rewrite import RecapMissingError, rewrite_markdown
from rosbag_util.recap.recap_builder import (
    build_recap,
    create_context,
    has_any_section,
    is_recap_up_to_date,
    markdown_path,
    recap_path,
    take_source_checksum,
    write_recap,
)
from rosbag_util.recap.recap_report import print_recap
from rosbag_util.settings import RECAP_DEFAULT_ODOM_TOPIC
from rosbag_util.updates.update_check import notify_if_update_available

EXIT_SOME_BAGS_FAILED = 1


def parse_arguments():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("bags", nargs="*", help="rosbag2 folders")
    parser.add_argument(
        "--bag-list",
        action="append",
        default=[],
        metavar="FILE",
        help="text file with one bag path per line (repeatable)",
    )
    parser.add_argument("--topic", default=RECAP_DEFAULT_ODOM_TOPIC, help="odometry topic")
    parser.add_argument(
        "--skip",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="ignore the first SECONDS of odometry (times stay relative to the first message)",
    )
    parser.add_argument("--force", action="store_true", help="rewrite up-to-date recaps too")
    parser.add_argument(
        "--markdown-only",
        action="store_true",
        help="only render recap.md again from the existing recap.json (the bag is not read)",
    )
    parser.add_argument(
        "--markdown-topic",
        action="append",
        metavar="TOPIC",
        help="marker topic to show in recap.md (repeatable; default: markers.markdown_topics, "
        "empty = all). recap.json keeps every topic",
    )
    parser.add_argument("--segments", action="store_true", help="print every motion segment")
    add_markers_launch_arguments(parser)
    arguments = parser.parse_args()
    try:
        arguments.bags = collect_bag_paths(arguments.bags, arguments.bag_list)
    except OSError as error:
        parser.error(f"cannot read bag list: {error}")
    if not arguments.bags:
        parser.error("no bags given (pass BAG_DIR arguments and/or --bag-list FILE)")
    arguments.markers_launch = markers_launch_from_arguments(parser, arguments)
    if arguments.markdown_only and (arguments.markers_launch or arguments.force):
        parser.error("--markdown-only reads no bag, so --markers-launch / --force do not apply")
    return arguments


def rewrite_bag_markdown(bag_path, shown_marker_topics):
    print(f"\n{bag_path}")
    try:
        rewrite_markdown(bag_path, shown_marker_topics)
    except (RecapMissingError, OSError) as error:
        print(f"  ERROR: {error}", file=sys.stderr)
        return False
    print(f"  wrote {markdown_path(bag_path)}")
    return True


def recap_bag(bag_path, arguments):
    """Prints what happened to the bag and returns True when it has a usable recap."""
    print(f"\n{bag_path}")
    try:
        source_checksum = take_source_checksum(bag_path)
        context = create_context(
            bag_path, arguments.topic, arguments.skip, arguments.markers_launch
        )
    except Exception as error:  # rosbag2 raises plain RuntimeError or its own errors
        print(f"  ERROR: {error}", file=sys.stderr)
        return False
    if not arguments.force and is_up_to_date(context, source_checksum):
        print(f"  up to date: {recap_path(bag_path)}")
        return True
    if context.markers_launch is None:
        return build_and_write(context, source_checksum, arguments)

    try:
        markers_bag = generate_markers(bag_path, context.markers_launch)
    except Exception as error:  # a failed process, or rosbag2 errors reading the bag
        print(f"  ERROR: generating markers failed: {error}", file=sys.stderr)
        discard_generated_markers(bag_path)
        return False
    print(f"  recorded the generated markers into {markers_bag}")
    try:
        context = dataclasses.replace(context, generated_markers_bag=markers_bag)
        return build_and_write(context, source_checksum, arguments)
    finally:
        if not context.markers_launch.keep_generated_bag:
            discard_generated_markers(bag_path)


def is_up_to_date(context, source_checksum):
    """A kept markers bag that was removed since makes the recap out of date, too."""
    launch = context.markers_launch
    if (
        launch
        and launch.keep_generated_bag
        and not os.path.isdir(generated_bag_path(context.bag_path))
    ):
        return False
    return is_recap_up_to_date(context, source_checksum)


def build_and_write(context, source_checksum, arguments):
    bag_path = context.bag_path
    document = build_recap(context, source_checksum)
    print_recap(document, arguments.segments)
    if not has_any_section(document):
        print("  nothing to write", file=sys.stderr)
        return False
    try:
        write_recap(document, arguments.markdown_topic)
    except (OSError, TypeError, ValueError) as error:
        print(f"  ERROR: cannot write {recap_path(bag_path)}: {error}", file=sys.stderr)
        return False
    print(f"  wrote {recap_path(document['bag'])} and {markdown_path(document['bag'])}")
    return "errors" not in document


def main():
    arguments = parse_arguments()
    if arguments.markdown_only:
        failed_bags = [
            bag for bag in arguments.bags if not rewrite_bag_markdown(bag, arguments.markdown_topic)
        ]
    else:
        failed_bags = [bag for bag in arguments.bags if not recap_bag(bag, arguments)]
    if failed_bags:
        print(f"\n{len(failed_bags)}/{len(arguments.bags)} bags failed", file=sys.stderr)
        sys.exit(EXIT_SOME_BAGS_FAILED)


if __name__ == "__main__":
    notify_if_update_available()
    main()
