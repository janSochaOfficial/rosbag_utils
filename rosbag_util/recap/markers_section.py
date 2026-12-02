"""The "markers" section: every visualization marker of the bag, one item per appearance.

An appearance is the time one marker (topic, ns, id) was visible without interruption; see
marker_tracker.py. Each item holds start_s / end_s (seconds from the bag start), why it ended,
how often it was updated, and its content as last shown: type, frame, colour, scale, first and
last position in its frame, points count, and its text with the history of text changes.

With --markers-launch, the markers recorded from the launch file are read too. A generated topic
replaces the bag's own topic of the same name; summary.generated_topics lists them.
"""

from collections import Counter, defaultdict

from rosbag_util.recap.marker_reader import MarkerStream
from rosbag_util.recap.marker_tracker import MarkerTracker
from rosbag_util.recap.recap_context import SectionResult

SECTION_NAME = "markers"


def summarize(topics, message_counts, items, generated_topics):
    items_by_topic = defaultdict(list)
    for item in items:
        items_by_topic[item["topic"]].append(item)
    topic_summaries = {}
    for topic in topics:
        topic_items = items_by_topic[topic]
        topic_summaries[topic] = {
            "markers_received": message_counts[topic],
            "appearances": len(topic_items),
            "distinct_markers": len({(item["ns"], item["id"]) for item in topic_items}),
            "types": dict(Counter(item["type"] for item in topic_items)),
        }
    summary = {"topic_count": len(topics), "appearances": len(items), "topics": topic_summaries}
    if generated_topics is not None:
        summary["generated_topics"] = generated_topics
    return summary


def open_marker_streams(context):
    """The bag's own marker stream, followed by the generated one if there is one."""
    if context.generated_markers_bag is None:
        return [MarkerStream(context.bag_path)]
    generated_stream = MarkerStream(context.generated_markers_bag)
    recorded_stream = MarkerStream(context.bag_path, skipped_topics=generated_stream.topics)
    return [recorded_stream, generated_stream]


def build_markers_section(context):
    streams = open_marker_streams(context)
    tracker = MarkerTracker(bag_end_s=context.bag_duration_s)
    message_counts = Counter()
    # the streams have no topic in common, and the tracker keeps each topic's markers apart
    for stream in streams:
        for topic, receive_stamp, marker in stream:
            message_counts[topic] += 1
            tracker.handle(topic, receive_stamp - context.time_origin_stamp, marker)
    items = [appearance.to_item() for appearance in tracker.finish()]
    topics = sorted(topic for stream in streams for topic in stream.topics)
    generated_topics = streams[-1].topics if context.generated_markers_bag else None
    summary = summarize(topics, message_counts, items, generated_topics)
    return SectionResult(items=items, summary=summary)
