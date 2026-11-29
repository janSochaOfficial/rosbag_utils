"""Builds the filter fields from the index boundaries and applies them to the bags."""

import math
from dataclasses import dataclass

from rosbag_util.filtering.filter_fields import DateField, FilterField, NumericField
from rosbag_util.filtering.topic_field import TopicField
from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.settings import (
    BYTES_PER_MEGABYTE,
    DATE_FORMAT,
    DATE_INPUT_CHARACTERS,
    DATE_STEP_SECONDS,
    DURATION_DISPLAY_DECIMALS,
    DURATION_STEP_SECONDS,
    LABEL_DATE_FROM,
    LABEL_DATE_TO,
    LABEL_DURATION_MAX,
    LABEL_DURATION_MIN,
    LABEL_SIZE_MAX,
    LABEL_TOPICS,
    NUMERIC_INPUT_CHARACTERS,
    SIZE_DISPLAY_DECIMALS,
    SIZE_STEP_MEGABYTES,
)


def round_down(value: float, decimals: int) -> float:
    scale = 10**decimals
    return math.floor(value * scale) / scale


def round_up(value: float, decimals: int) -> float:
    """Upper boundaries are rounded up so the displayed default never excludes the extreme bag."""
    scale = 10**decimals
    return math.ceil(value * scale) / scale


@dataclass
class BagFilter:
    topics: TopicField
    duration_min: NumericField
    duration_max: NumericField
    size_max: NumericField
    date_from: DateField
    date_to: DateField

    @property
    def fields_in_order(self) -> list[FilterField]:
        return [
            self.topics,
            self.duration_min,
            self.duration_max,
            self.size_max,
            self.date_from,
            self.date_to,
        ]

    def matches(self, bag: BagRecord) -> bool:
        if not set(self.topics.selected_topics).issubset(bag.topics):
            return False
        size_megabytes = bag.size_bytes / BYTES_PER_MEGABYTE
        bag_timestamp = bag.start_time.timestamp()
        boundary_checks = (
            (self.duration_min.value, lambda lower: bag.duration_seconds >= lower),
            (self.duration_max.value, lambda upper: bag.duration_seconds <= upper),
            (self.size_max.value, lambda upper: size_megabytes <= upper),
            (self.date_from.value, lambda lower: bag_timestamp >= lower),
            (self.date_to.value, lambda upper: bag_timestamp <= upper),
        )
        # an invalid (half-typed) field is ignored instead of hiding every bag
        return all(check(limit) for limit, check in boundary_checks if limit is not None)

    def apply(self, bags: list[BagRecord]) -> list[BagRecord]:
        return [bag for bag in bags if self.matches(bag)]

    def reset(self) -> None:
        self.topics.selected_topics.clear()
        for field in self.fields_in_order:
            field.clear()


def build_bag_filter(bags: list[BagRecord]) -> BagFilter:
    all_topics = sorted({topic for bag in bags for topic in bag.topics})
    durations = [bag.duration_seconds for bag in bags] or [0.0]
    sizes_megabytes = [bag.size_bytes / BYTES_PER_MEGABYTE for bag in bags] or [0.0]
    timestamps = [bag.start_time.timestamp() for bag in bags] or [0.0]

    shortest_duration = round_down(min(durations), DURATION_DISPLAY_DECIMALS)
    longest_duration = round_up(max(durations), DURATION_DISPLAY_DECIMALS)
    largest_size = round_up(max(sizes_megabytes), SIZE_DISPLAY_DECIMALS)
    earliest_date = math.floor(min(timestamps))
    latest_date = math.ceil(max(timestamps))

    def make_duration_field(label: str, default_value: float) -> NumericField:
        return NumericField(
            label,
            default_value,
            shortest_duration,
            longest_duration,
            DURATION_STEP_SECONDS,
            DURATION_DISPLAY_DECIMALS,
            NUMERIC_INPUT_CHARACTERS,
        )

    def make_date_field(label: str, default_value: float) -> DateField:
        return DateField(
            label,
            default_value,
            earliest_date,
            latest_date,
            DATE_STEP_SECONDS,
            DATE_FORMAT,
            DATE_INPUT_CHARACTERS,
        )

    return BagFilter(
        topics=TopicField(LABEL_TOPICS, all_topics),
        duration_min=make_duration_field(LABEL_DURATION_MIN, shortest_duration),
        duration_max=make_duration_field(LABEL_DURATION_MAX, longest_duration),
        size_max=NumericField(
            LABEL_SIZE_MAX,
            largest_size,
            0.0,
            largest_size,
            SIZE_STEP_MEGABYTES,
            SIZE_DISPLAY_DECIMALS,
            NUMERIC_INPUT_CHARACTERS,
        ),
        date_from=make_date_field(LABEL_DATE_FROM, earliest_date),
        date_to=make_date_field(LABEL_DATE_TO, latest_date),
    )
