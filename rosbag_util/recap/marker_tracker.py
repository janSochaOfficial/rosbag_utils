"""Turns the stream of marker messages into appearances: the time each marker (topic, ns, id)
was visible, following the rules RViz uses.

    ADD / MODIFY  shows or updates the marker
    DELETE        removes it
    DELETEALL     removes every marker of the topic (of its namespace, if one is given)
    lifetime > 0  removes it when it is not updated for that long

Many publishers clear and re-send their markers on every update. A marker shown again within
rejoin_gap_s of being removed therefore continues its previous appearance instead of starting
a new one.
"""

from dataclasses import dataclass, field

from visualization_msgs.msg import Marker

from rosbag_util.recap.color_names import closest_color_name
from rosbag_util.recap.marker_geometry import (
    color_hex,
    marker_position,
    marker_type_name,
    position_dict,
)
from rosbag_util.settings import RECAP_MARKER_MAX_TEXT_CHANGES, RECAP_MARKER_REJOIN_GAP_S

NANOSECONDS_TO_SECONDS = 1e-9
ENDED_BY_DELETE = "delete"
ENDED_BY_LIFETIME = "lifetime"
ENDED_BY_BAG_END = "bag_end"


@dataclass
class MarkerAppearance:
    topic: str
    namespace: str
    marker_id: int
    start_s: float
    end_s: float | None = None
    ended_by: str | None = None
    expires_at_s: float | None = None
    update_count: int = 0
    last_marker: Marker | None = None
    first_position: tuple | None = None
    text_changes: list = field(default_factory=list)  # (time [s], text), capped
    text_change_count: int = 0

    def update(self, marker, time_s):
        lifetime_s = marker.lifetime.sec + marker.lifetime.nanosec * NANOSECONDS_TO_SECONDS
        self.expires_at_s = time_s + lifetime_s if lifetime_s > 0 else None
        self.update_count += 1
        if self.first_position is None:
            self.first_position = marker_position(marker)
        previous_text = self.last_marker.text if self.last_marker is not None else ""
        if marker.text and marker.text != previous_text:
            self.text_change_count += 1
            if len(self.text_changes) < RECAP_MARKER_MAX_TEXT_CHANGES:
                self.text_changes.append((time_s, marker.text))
        self.last_marker = marker

    def is_expired_at(self, time_s):
        return self.expires_at_s is not None and self.expires_at_s < time_s

    def close(self, end_s, ended_by):
        self.end_s = end_s
        self.ended_by = ended_by

    def reopen(self):
        self.end_s = None
        self.ended_by = None

    def to_item(self):
        marker = self.last_marker
        item = {
            "topic": self.topic,
            "ns": self.namespace,
            "id": self.marker_id,
            "type": marker_type_name(marker),
            "frame": marker.header.frame_id,
            "start_s": self.start_s,
            "end_s": self.end_s,
            "duration_s": self.end_s - self.start_s,
            "ended_by": self.ended_by,
            "updates": self.update_count,
            "color": color_hex(marker.color),
            "color_name": closest_color_name(color_hex(marker.color)),
            "scale": {"x": marker.scale.x, "y": marker.scale.y, "z": marker.scale.z},
            "position": {
                "first": position_dict(self.first_position),
                "last": position_dict(marker_position(marker)),
            },
        }
        if marker.points:
            item["points"] = len(marker.points)
        if self.text_change_count:
            item["text"] = marker.text
            item["text_changes"] = self.text_change_count
            item["texts"] = [{"time_s": time_s, "text": text} for time_s, text in self.text_changes]
        return item


class MarkerTracker:
    def __init__(self, bag_end_s):
        self.bag_end_s = bag_end_s
        self.visible = {}  # (topic, ns, id) -> MarkerAppearance
        self.last_closed = {}  # (topic, ns, id) -> its latest removed appearance, may rejoin
        self.finished = []

    def close(self, key, end_s, ended_by):
        appearance = self.visible.pop(key)
        if appearance.is_expired_at(end_s):
            end_s, ended_by = appearance.expires_at_s, ENDED_BY_LIFETIME
        appearance.close(end_s, ended_by)
        previous = self.last_closed.pop(key, None)
        if previous is not None and previous is not appearance:
            self.finished.append(previous)
        self.last_closed[key] = appearance

    def handle(self, topic, time_s, marker):
        key = (topic, marker.ns, marker.id)
        if marker.action == Marker.DELETEALL:
            self.delete_all(topic, marker.ns, time_s)
        elif marker.action == Marker.DELETE:
            if key in self.visible:
                self.close(key, time_s, ENDED_BY_DELETE)
        else:  # ADD and MODIFY
            self.show(key, time_s, marker)

    def show(self, key, time_s, marker):
        appearance = self.visible.get(key)
        if appearance is not None and appearance.is_expired_at(time_s):
            self.close(key, time_s, ENDED_BY_LIFETIME)
            appearance = None
        if appearance is None:
            appearance = self.rejoin_or_start(key, time_s)
            self.visible[key] = appearance
        appearance.update(marker, time_s)

    def rejoin_or_start(self, key, time_s):
        previous = self.last_closed.get(key)
        if previous is not None and time_s - previous.end_s <= RECAP_MARKER_REJOIN_GAP_S:
            del self.last_closed[key]
            previous.reopen()
            return previous
        return MarkerAppearance(*key, start_s=time_s)

    def delete_all(self, topic, namespace, time_s):
        for key in [key for key in self.visible if key[0] == topic]:
            if not namespace or key[1] == namespace:
                self.close(key, time_s, ENDED_BY_DELETE)

    def finish(self):
        """Every appearance, in order of appearing. Markers still shown last until the bag ends."""
        for key in list(self.visible):
            self.close(key, self.bag_end_s, ENDED_BY_BAG_END)
        return sorted(
            self.finished + list(self.last_closed.values()),
            key=lambda item: (item.start_s, item.topic, item.namespace, item.marker_id),
        )
