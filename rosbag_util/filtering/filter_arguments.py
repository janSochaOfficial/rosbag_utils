"""Command line options that set the bag filters, for --no-tui mode or to prefill the TUI."""

import argparse
from datetime import datetime

from rosbag_util.filtering.bag_filter import BagFilter
from rosbag_util.filtering.filter_fields import DateField, NumericField
from rosbag_util.settings import DATE_FORMAT

DATE_FORMAT_HELP = DATE_FORMAT.replace("%", "%%")


def non_negative_float(text: str) -> float:
    value = float(text)
    if value < 0:
        raise argparse.ArgumentTypeError(f"must not be negative: {text}")
    return value


def parse_date_argument(text: str) -> datetime:
    """Accepts the configured date format or any ISO date, e.g. 2024-05-01 or 2024-05-01T12:00."""
    try:
        return datetime.strptime(text, DATE_FORMAT)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"cannot read date '{text}', use '{DATE_FORMAT}' or ISO format (YYYY-MM-DD)"
        ) from None


def add_filter_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("filters (all optional; unset ones match every bag)")
    group.add_argument(
        "--topic",
        dest="topics",
        action="append",
        default=[],
        metavar="TOPIC",
        help="required topic; repeat it to require several (a bag must have all of them)",
    )
    group.add_argument(
        "--duration-min", type=non_negative_float, metavar="SECONDS", help="shortest duration"
    )
    group.add_argument(
        "--duration-max", type=non_negative_float, metavar="SECONDS", help="longest duration"
    )
    group.add_argument("--size-max", type=non_negative_float, metavar="MB", help="largest size")
    group.add_argument(
        "--date-from",
        type=parse_date_argument,
        metavar="DATE",
        help=f"earliest start time ('{DATE_FORMAT_HELP}' or ISO, e.g. 2024-05-01)",
    )
    group.add_argument(
        "--date-to",
        type=parse_date_argument,
        metavar="DATE",
        help="latest start time (a date alone means its midnight)",
    )


def set_numeric_field(field: NumericField, value: float | None) -> None:
    # stored unrounded, so 10.25 filters as 10.25 even though the TUI shows fewer decimals
    if value is not None:
        field.text = repr(value)


def set_date_field(field: DateField, value: datetime | None) -> None:
    if value is not None:
        field.text = field.format_value(value.timestamp())


def apply_filter_arguments(bag_filter: BagFilter, arguments: argparse.Namespace) -> list[str]:
    """Sets the fields from the parsed options and returns warnings for the user."""
    warnings = []
    for topic in arguments.topics:
        if topic not in bag_filter.topics.available_topics:
            warnings.append(f"topic {topic} is in none of the bags, so no bag can match")
        if topic not in bag_filter.topics.selected_topics:
            bag_filter.topics.selected_topics.append(topic)
    set_numeric_field(bag_filter.duration_min, arguments.duration_min)
    set_numeric_field(bag_filter.duration_max, arguments.duration_max)
    set_numeric_field(bag_filter.size_max, arguments.size_max)
    set_date_field(bag_filter.date_from, arguments.date_from)
    set_date_field(bag_filter.date_to, arguments.date_to)
    return warnings
