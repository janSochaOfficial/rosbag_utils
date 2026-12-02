"""What every recap section gets: the bag, the options of this run and the common time base."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RecapContext:
    bag_path: str
    odom_topic: str
    skip_s: float
    time_origin_stamp: float  # recording start (Unix time); every *_s time counts from it
    bag_duration_s: float
    markers_launch: object = None  # MarkersLaunch of --markers-launch, or None
    generated_markers_bag: str | None = None  # its recording, read next to the bag's own markers


@dataclass(frozen=True)
class SectionResult:
    items: list  # written as the document's <section name> array
    summary: dict  # written as summary.<section name>
