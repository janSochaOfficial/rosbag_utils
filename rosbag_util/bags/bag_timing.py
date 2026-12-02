"""Recording start and length of a bag, from its metadata. Needs a sourced ROS 2 environment."""

import rosbag2_py

NANOSECONDS_TO_SECONDS = 1e-9


def read_bag_time_span(bag_path):
    """(start as Unix time [s], duration [s]) of the recording."""
    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=bag_path, storage_id=""),
        rosbag2_py.ConverterOptions("", ""),
    )
    metadata = reader.get_metadata()
    return (
        metadata.starting_time.nanoseconds * NANOSECONDS_TO_SECONDS,
        metadata.duration.nanoseconds * NANOSECONDS_TO_SECONDS,
    )
