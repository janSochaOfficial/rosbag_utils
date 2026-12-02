"""Builds the recap document of a bag from its sections and writes it into the bag folder.

    {
      "format_version": 6,
      "generator": "rosbag_recap",
      "generated_at": "<UTC ISO time>",
      "bag": "/abs/bag",
      "source_checksum": "<fingerprint of the bag folder when it was read>",
      "time_origin_stamp": 1794752527.54,  # bag start (Unix time); every *_s counts from it
      "bag_duration_s": 60.55,
      "settings": {...},             # everything the content depends on, incl. markers_launch
      "summary": {"motion": {...}, "markers": {...}},  # one entry per section that succeeded
      "errors": {"<section>": "..."},  # only sections that failed
      "motion": [...],               # one array per section that succeeded
      "markers": [...]
    }

Next to it, recap.md (recap_markdown.py) shows the same in short, readable form.

To add a section, write a function that takes a RecapContext
and returns a SectionResult, register it in SECTION_BUILDERS and add its settings to
recap_settings(). Sections fail independently, so one missing topic does not lose the others.
"""

import json
import os
from datetime import datetime, timezone

from rosbag_util.bags.bag_timing import read_bag_time_span
from rosbag_util.caching.fingerprint import fingerprint_path
from rosbag_util.caching.folder_cache import write_json_atomically, write_text_atomically
from rosbag_util.recap import markers_section, motion_section
from rosbag_util.recap.recap_context import RecapContext
from rosbag_util.recap.recap_markdown import render_markdown
from rosbag_util.settings import (
    RECAP_DETECT_REVERSE,
    RECAP_JSON_FLOAT_DECIMALS,
    RECAP_JSON_INDENT,
    RECAP_MARKDOWN_FILENAME,
    RECAP_MARKER_COLOR_NAMES,
    RECAP_MARKER_EXCLUDE_TOPICS,
    RECAP_MARKER_MAX_TEXT_CHANGES,
    RECAP_MARKER_REJOIN_GAP_S,
    RECAP_MARKER_TOPICS,
    RECAP_MIN_CURVE_TURN_DEG,
    RECAP_MIN_SEGMENT_S,
    RECAP_MIN_STATIC_TURN_DEG,
    RECAP_MOVING_SPEED_MS,
    RECAP_OUTPUT_FILENAME,
    RECAP_POSITION_SMOOTH_S,
    RECAP_RATE_SMOOTH_S,
    RECAP_RESAMPLE_HZ,
    RECAP_STRAIGHT_MIN_RADIUS_M,
    RECAP_TURNING_RATE_DPS,
)

RECAP_FORMAT_VERSION = 6  # bump when the document layout or a section's algorithm changes
GENERATOR_NAME = "rosbag_recap"
SECTION_BUILDERS = {
    motion_section.SECTION_NAME: motion_section.build_motion_section,
    markers_section.SECTION_NAME: markers_section.build_markers_section,
}


def create_context(bag_path, odom_topic, skip_s, markers_launch=None):
    """Reads the bag's recording start, the time base of every section. Raises when the bag
    cannot be opened. With markers_launch, add generated_markers_bag (dataclasses.replace) once
    the markers are recorded."""
    time_origin_stamp, bag_duration_s = read_bag_time_span(bag_path)
    return RecapContext(
        bag_path=bag_path,
        odom_topic=odom_topic,
        skip_s=skip_s,
        time_origin_stamp=time_origin_stamp,
        bag_duration_s=bag_duration_s,
        markers_launch=markers_launch,
    )


def recap_path(bag_path):
    return os.path.join(bag_path, RECAP_OUTPUT_FILENAME)


def markdown_path(bag_path):
    return os.path.join(bag_path, RECAP_MARKDOWN_FILENAME)


def recap_settings(context):
    return {
        "odom_topic": context.odom_topic,
        "skip_s": context.skip_s,
        "resample_hz": RECAP_RESAMPLE_HZ,
        "position_smooth_s": RECAP_POSITION_SMOOTH_S,
        "rate_smooth_s": RECAP_RATE_SMOOTH_S,
        "moving_speed_ms": RECAP_MOVING_SPEED_MS,
        "turning_rate_dps": RECAP_TURNING_RATE_DPS,
        "straight_min_radius_m": RECAP_STRAIGHT_MIN_RADIUS_M,
        "min_segment_s": RECAP_MIN_SEGMENT_S,
        "min_static_turn_deg": RECAP_MIN_STATIC_TURN_DEG,
        "min_curve_turn_deg": RECAP_MIN_CURVE_TURN_DEG,
        "detect_reverse": RECAP_DETECT_REVERSE,
        "marker_topics": RECAP_MARKER_TOPICS,
        "marker_exclude_topics": RECAP_MARKER_EXCLUDE_TOPICS,
        "marker_max_text_changes": RECAP_MARKER_MAX_TEXT_CHANGES,
        "marker_rejoin_gap_s": RECAP_MARKER_REJOIN_GAP_S,
        "marker_color_names": RECAP_MARKER_COLOR_NAMES,
        # the markdown_* settings only change recap.md: --markdown-only applies them
        "markers_launch": context.markers_launch.settings() if context.markers_launch else None,
    }


def round_floats(value, decimals):
    if isinstance(value, float):
        return round(value, decimals)
    if isinstance(value, dict):
        return {key: round_floats(item, decimals) for key, item in value.items()}
    if isinstance(value, list):
        return [round_floats(item, decimals) for item in value]
    return value


def read_existing_recap(bag_path):
    try:
        with open(recap_path(bag_path), encoding="utf-8") as recap_file:
            return json.load(recap_file)
    except (OSError, ValueError):
        return None


def is_recap_up_to_date(context, source_checksum):
    """True when the recap was written by this version, from the same bag files and settings,
    and every section succeeded."""
    existing = read_existing_recap(context.bag_path)
    if not isinstance(existing, dict):
        return False
    settings = round_floats(recap_settings(context), RECAP_JSON_FLOAT_DECIMALS)
    return (
        existing.get("format_version") == RECAP_FORMAT_VERSION
        and existing.get("source_checksum") == source_checksum
        and existing.get("settings") == settings
        and not existing.get("errors")
        and all(name in existing for name in SECTION_BUILDERS)
        and os.path.isfile(markdown_path(context.bag_path))
    )


def build_recap(context, source_checksum):
    document = {
        "format_version": RECAP_FORMAT_VERSION,
        "generator": GENERATOR_NAME,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bag": os.path.abspath(context.bag_path),
        "source_checksum": source_checksum,
        "time_origin_stamp": context.time_origin_stamp,
        "bag_duration_s": context.bag_duration_s,
        "settings": recap_settings(context),
        "summary": {},
        "errors": {},
    }
    for section_name, build_section in SECTION_BUILDERS.items():
        try:
            result = build_section(context)
        except Exception as error:  # one failing section must not lose the others
            document["errors"][section_name] = str(error)
            continue
        document["summary"][section_name] = result.summary
        document[section_name] = result.items
    if not document["errors"]:
        del document["errors"]
    return round_floats(document, RECAP_JSON_FLOAT_DECIMALS)


def has_any_section(document):
    return any(name in document for name in SECTION_BUILDERS)


def take_source_checksum(bag_path):
    """Taken before the bag is read, so a bag still being written shows up as changed next run."""
    if not os.path.isdir(bag_path):
        raise RuntimeError("not a bag folder")
    return fingerprint_path(bag_path)


def write_recap(document, shown_marker_topics=None):
    """Writes recap.json and recap.md into the bag folder."""
    write_json_atomically(recap_path(document["bag"]), document, indent=RECAP_JSON_INDENT)
    markdown = render_markdown(document, shown_marker_topics)
    write_text_atomically(markdown_path(document["bag"]), markdown)
