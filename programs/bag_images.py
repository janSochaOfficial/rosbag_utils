#!/usr/bin/env python3
"""Browse the images of a rosbag2 bag in the terminal, rendered with chafa.

    source /opt/ros/jazzy/setup.bash
    python3 bag_images.py BAG_DIR [--topic TOPIC] [--step SECONDS] [--start SECONDS]
                                  [--list-topics]

Left / right jump backward / forward by the step (default from config/bag_images.yaml),
up / down change the step, Home / End go to the first / last image, Tab switches
to the next image topic, q or Esc quits.

Works with sensor_msgs/msg/Image (rgb8, bgr8, rgba8, bgra8, mono8, mono16, 16UC1,
32FC1, yuv422, bayer shown as gray) and sensor_msgs/msg/CompressedImage (JPEG, PNG,
compressedDepth). Needs chafa (sudo apt install chafa).
"""

import argparse
import os
import shutil
import sys

# programs/ is run directly, so make the project folder (holding rosbag_util/) importable
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIRECTORY)

from rosbag_util.images.bag_image_reader import BagImageReader
from rosbag_util.images.image_browser import CHAFA_EXECUTABLE, ImageBrowser
from rosbag_util.settings import IMAGE_DEFAULT_STEP_SECONDS
from rosbag_util.updates.update_check import notify_if_update_available


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("bag", help="rosbag2 folder")
    ap.add_argument("--topic", help="image topic to start on (default: first one, sorted by name)")
    ap.add_argument(
        "--step",
        type=float,
        default=IMAGE_DEFAULT_STEP_SECONDS,
        metavar="SECONDS",
        help="time jumped by one left / right press",
    )
    ap.add_argument(
        "--start", type=float, default=0.0, metavar="SECONDS", help="start this far into the bag"
    )
    ap.add_argument("--list-topics", action="store_true", help="print the image topics and exit")
    args = ap.parse_args()

    if args.step <= 0:
        ap.error("--step must be positive")
    try:
        reader = BagImageReader(args.bag)
    except RuntimeError as error:
        ap.error(f"cannot open {args.bag}: {error}")
    if args.list_topics:
        for topic in reader.image_topics:
            print(f"{topic}  ({reader.topic_types[topic]})")
        return
    if not reader.image_topics:
        ap.error(f"{args.bag} has no sensor_msgs Image or CompressedImage topics")
    if shutil.which(CHAFA_EXECUTABLE) is None:
        ap.error("chafa not found; install it with: sudo apt install chafa")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        ap.error("needs an interactive terminal")
    try:
        reader.select_topic(args.topic or reader.image_topics[0])
    except ValueError as error:
        ap.error(str(error))

    ImageBrowser(reader, args.step).run(args.start)


if __name__ == "__main__":
    notify_if_update_available()
    main()
