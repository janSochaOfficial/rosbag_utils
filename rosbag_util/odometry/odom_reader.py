"""Reads nav_msgs/Odometry from a rosbag2 folder. Needs a sourced ROS 2 environment."""

import math

import numpy as np
import rosbag2_py
from nav_msgs.msg import Odometry
from rclpy.serialization import deserialize_message

MIN_ODOM_MESSAGES = 3  # fewer cannot be differentiated
DUPLICATE_STAMP_TOLERANCE_S = 1e-6
NANOSECONDS_TO_SECONDS = 1e-9


def yaw_from_quaternion(orientation):
    return math.atan2(
        2.0 * (orientation.w * orientation.z + orientation.x * orientation.y),
        1.0 - 2.0 * (orientation.y * orientation.y + orientation.z * orientation.z),
    )


def read_odom(bag_dir, topic):
    """Rows of (header stamp [s], x, y, yaw), sorted by stamp, duplicate stamps dropped."""
    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=bag_dir, storage_id=""), rosbag2_py.ConverterOptions("", "")
    )
    topics = {t.name: t.type for t in reader.get_all_topics_and_types()}
    if topic not in topics:
        raise RuntimeError(f"{topic} not in bag (has: {', '.join(sorted(topics))})")
    reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))
    rows = []
    while reader.has_next():
        _, data, _ = reader.read_next()
        msg = deserialize_message(data, Odometry)
        position = msg.pose.pose.position
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * NANOSECONDS_TO_SECONDS
        rows.append((stamp, position.x, position.y, yaw_from_quaternion(msg.pose.pose.orientation)))
    if len(rows) < MIN_ODOM_MESSAGES:
        raise RuntimeError(f"only {len(rows)} {topic} messages")
    rows = np.array(sorted(rows))
    is_new_stamp = np.concatenate(([True], np.diff(rows[:, 0]) > DUPLICATE_STAMP_TOLERANCE_S))
    return rows[is_new_stamp]
