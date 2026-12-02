"""Every visualization_msgs Marker of a bag, MarkerArrays unpacked, in recording order."""

import rosbag2_py
from rclpy.serialization import deserialize_message
from visualization_msgs.msg import Marker, MarkerArray

from rosbag_util.settings import RECAP_MARKER_EXCLUDE_TOPICS, RECAP_MARKER_TOPICS

MESSAGE_CLASSES = {
    "visualization_msgs/msg/Marker": Marker,
    "visualization_msgs/msg/MarkerArray": MarkerArray,
}
NANOSECONDS_TO_SECONDS = 1e-9


def select_marker_topics(topic_types):
    """Marker topics to recap: the configured ones (all if none are), minus the excluded."""
    marker_topics = [
        name for name, type_name in topic_types.items() if type_name in MESSAGE_CLASSES
    ]
    if RECAP_MARKER_TOPICS:
        marker_topics = [name for name in marker_topics if name in RECAP_MARKER_TOPICS]
    return sorted(name for name in marker_topics if name not in RECAP_MARKER_EXCLUDE_TOPICS)


class MarkerStream:
    """Iterate to get (topic, receive time [Unix s], Marker); .topics lists the topics read."""

    def __init__(self, bag_path, skipped_topics=()):
        self.reader = rosbag2_py.SequentialReader()
        self.reader.open(
            rosbag2_py.StorageOptions(uri=bag_path, storage_id=""),
            rosbag2_py.ConverterOptions("", ""),
        )
        self.topic_types = {
            topic.name: topic.type for topic in self.reader.get_all_topics_and_types()
        }
        selected_topics = select_marker_topics(self.topic_types)
        self.topics = [name for name in selected_topics if name not in skipped_topics]

    def __iter__(self):
        if not self.topics:
            return
        self.reader.set_filter(rosbag2_py.StorageFilter(topics=self.topics))
        while self.reader.has_next():
            topic, data, receive_time_ns = self.reader.read_next()
            message = deserialize_message(data, MESSAGE_CLASSES[self.topic_types[topic]])
            markers = message.markers if isinstance(message, MarkerArray) else [message]
            for marker in markers:
                yield topic, receive_time_ns * NANOSECONDS_TO_SECONDS, marker
