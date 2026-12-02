"""Seeks through the image topics of one bag by time. Needs a sourced ROS 2 environment."""

from dataclasses import dataclass

import rosbag2_py
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import CompressedImage, Image

from rosbag_util.images.image_encoding import compressed_image_bytes, raw_image_png
from rosbag_util.settings import NANOSECONDS_PER_SECOND

END_OF_BAG_MESSAGE = "end of bag"
START_OF_BAG_MESSAGE = "start of bag"

IMAGE_MESSAGE_TYPES = {
    "sensor_msgs/msg/Image": Image,
    "sensor_msgs/msg/CompressedImage": CompressedImage,
}


@dataclass
class Frame:
    timestamp_ns: int  # bag receive time
    message: object
    message_type: str

    def chafa_input(self, max_width: int) -> bytes:
        if self.message_type == "sensor_msgs/msg/CompressedImage":
            return compressed_image_bytes(self.message)
        return raw_image_png(self.message, max_width)

    def description(self) -> str:
        if self.message_type == "sensor_msgs/msg/CompressedImage":
            return self.message.format or "compressed"
        return f"{self.message.width}x{self.message.height} {self.message.encoding}"


class BagImageReader:
    """Not thread safe: each thread that reads needs its own BagImageReader."""

    def __init__(self, bag_path: str):
        self.bag_path = bag_path
        self.reader = rosbag2_py.SequentialReader()
        self.reader.open(
            rosbag2_py.StorageOptions(uri=bag_path, storage_id=""),
            rosbag2_py.ConverterOptions("", ""),
        )
        metadata = self.reader.get_metadata()
        self.start_ns = metadata.starting_time.nanoseconds
        self.end_ns = self.start_ns + metadata.duration.nanoseconds
        self.topic_types = {
            topic.name: topic.type
            for topic in self.reader.get_all_topics_and_types()
            if topic.type in IMAGE_MESSAGE_TYPES
        }
        self.image_topics = sorted(self.topic_types)
        self.topic = None

    def select_topic(self, topic: str) -> None:
        if topic not in self.topic_types:
            raise ValueError(
                f"{topic} is not an image topic (image topics: "
                f"{', '.join(self.image_topics) or 'none'})"
            )
        self.topic = topic
        self.reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))

    def first_frame_at_or_after(self, timestamp_ns: int) -> Frame | None:
        self.reader.seek(max(timestamp_ns, self.start_ns))
        return self.read_frame() if self.reader.has_next() else None

    def last_frame_before(self, timestamp_ns: int) -> Frame | None:
        """Searches backwards in a doubling window; reads the raw bytes, deserializes one."""
        window_ns = NANOSECONDS_PER_SECOND
        while True:
            window_start_ns = max(self.start_ns, timestamp_ns - window_ns)
            self.reader.seek(window_start_ns)
            last_found = None
            while self.reader.has_next():
                _, data, message_timestamp_ns = self.reader.read_next()
                if message_timestamp_ns >= timestamp_ns:
                    break
                last_found = (data, message_timestamp_ns)
            if last_found is not None:
                return self.to_frame(*last_found)
            if window_start_ns == self.start_ns:
                return None
            window_ns *= 2

    def last_frame(self) -> Frame | None:
        return self.last_frame_before(self.end_ns + 1)

    def step(self, current_ns: int, step_count: int, step_ns: int) -> tuple[Frame | None, str]:
        """Frame step_count steps of step_ns away (> 0 forward, < 0 backward) and a status
        message for the start / end of the bag. Always moves at least one frame."""
        target_ns = current_ns + step_count * step_ns
        message = ""
        if step_count > 0:
            frame = self.first_frame_at_or_after(target_ns)
            if frame is None:
                frame = self.last_frame()
                message = END_OF_BAG_MESSAGE
        else:
            frame = self.first_frame_at_or_after(target_ns)
            if frame is None or frame.timestamp_ns >= current_ns:
                # step shorter than the frame interval: go to the previous frame instead
                frame = self.last_frame_before(current_ns)
            if frame is None or target_ns <= self.start_ns:
                message = START_OF_BAG_MESSAGE
        return frame, message

    def read_frame(self) -> Frame:
        _, data, timestamp_ns = self.reader.read_next()
        return self.to_frame(data, timestamp_ns)

    def to_frame(self, data: bytes, timestamp_ns: int) -> Frame:
        message_type = self.topic_types[self.topic]
        message = deserialize_message(data, IMAGE_MESSAGE_TYPES[message_type])
        return Frame(timestamp_ns, message, message_type)
