"""recap.md: a short human-readable version of the recap document.

A summary of the bag first, then one part per section. To show a new section, add a function
that takes the document and returns markdown lines to SECTION_RENDERERS.
"""

import os
from datetime import datetime

from rosbag_util.recap.markers_markdown import count_noun, render_markers
from rosbag_util.recap.markers_section import SECTION_NAME as MARKERS_SECTION_NAME
from rosbag_util.recap.motion_description import (
    describe_motion,
    format_counts,
    format_durations,
)
from rosbag_util.recap.motion_section import SECTION_NAME as MOTION_SECTION_NAME
from rosbag_util.settings import DATE_FORMAT


def format_recording_time(stamp):
    return datetime.fromtimestamp(stamp).strftime(DATE_FORMAT)


def render_summary(document):
    lines = [f"# Recap: {os.path.basename(document['bag'])}", ""]
    lines += [
        f"- **Bag:** `{document['bag']}`",
        f"- **Recorded:** {format_recording_time(document['time_origin_stamp'])}, "
        f"{document['bag_duration_s']:.1f} s. All times below are seconds from this start.",
    ]
    motion_summary = document["summary"].get(MOTION_SECTION_NAME)
    if motion_summary is not None:
        duration_s = motion_summary["end_s"] - motion_summary["start_s"]
        average_speed = motion_summary["distance_m"] / duration_s if duration_s > 0 else 0.0
        lines += [
            f"- **Odometry:** {motion_summary['start_s']:.1f} - {motion_summary['end_s']:.1f} s",
            f"- **Distance:** {motion_summary['distance_m']:.1f} m "
            f"(average {average_speed:.2f} m/s)",
            f"- **Total rotation:** {motion_summary['total_turn_deg']:.0f}°",
            f"- **Segments:** {sum(motion_summary['segment_counts'].values())} "
            f"({format_counts(motion_summary['segment_counts'])})",
            f"- **Time spent:** {format_durations(motion_summary['durations_by_type_s'])}",
        ]
    markers_summary = document["summary"].get(MARKERS_SECTION_NAME)
    if markers_summary is not None:
        lines.append(
            f"- **Markers:** {count_noun(markers_summary['appearances'], 'appearance')} on "
            f"{count_noun(markers_summary['topic_count'], 'topic')}"
        )
    markers_launch = document["settings"].get("markers_launch")
    if markers_launch:
        arguments = " ".join(markers_launch["arguments"])
        lines.append(
            f"- **Generated markers:** from `{markers_launch['launch_file']}`"
            + (f" (`{arguments}`)" if arguments else "")
            + " run on a replay of the bag"
        )
    lines.append(f"- **Generated:** {document['generated_at']}")
    return lines


def render_errors(document):
    errors = document.get("errors")
    if not errors:
        return []
    lines = ["", "## Errors", ""]
    lines += [f"- **{section_name}:** {error}" for section_name, error in errors.items()]
    return lines


def render_motion(document, _shown_marker_topics):
    lines = [
        "",
        "## Motion",
        "",
        "| # | Time [s] | Duration [s] | Motion |",
        "|--:|---------:|-------------:|--------|",
    ]
    for number, segment in enumerate(document[MOTION_SECTION_NAME], start=1):
        lines.append(
            f"| {number} | {segment['start_s']:.1f} - {segment['end_s']:.1f} "
            f"| {segment['duration_s']:.1f} | {describe_motion(segment)} |"
        )
    return lines


SECTION_RENDERERS = {
    MOTION_SECTION_NAME: render_motion,
    MARKERS_SECTION_NAME: render_markers,
}


def render_markdown(document, shown_marker_topics=None):
    """shown_marker_topics: --markdown-topic, or None for the markdown_topics setting."""
    lines = render_summary(document) + render_errors(document)
    for section_name, render_section in SECTION_RENDERERS.items():
        if section_name in document:
            lines += render_section(document, shown_marker_topics)
    return "\n".join(lines) + "\n"
