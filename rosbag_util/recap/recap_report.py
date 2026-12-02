"""What bag_recap prints about each bag."""

import sys

from rosbag_util.recap.markers_markdown import count_noun
from rosbag_util.recap.markers_section import SECTION_NAME as MARKERS_SECTION_NAME
from rosbag_util.recap.motion_description import describe_motion, format_counts
from rosbag_util.recap.motion_section import SECTION_NAME as MOTION_SECTION_NAME


def print_markers_line(document):
    markers_summary = document["summary"].get(MARKERS_SECTION_NAME)
    if markers_summary is None:
        return
    print(
        f"  markers: {count_noun(markers_summary['appearances'], 'appearance')} on "
        f"{count_noun(markers_summary['topic_count'], 'topic')}"
    )


def print_recap(document, should_list_segments):
    for section_name, error in document.get("errors", {}).items():
        print(f"  ERROR in {section_name}: {error}", file=sys.stderr)
    print_markers_line(document)
    print_motion(document, should_list_segments)


def print_motion(document, should_list_segments):
    motion_summary = document["summary"].get(MOTION_SECTION_NAME)
    if motion_summary is None:
        return
    duration_s = motion_summary["end_s"] - motion_summary["start_s"]
    segment_count = len(document[MOTION_SECTION_NAME])
    print(
        f"  motion: {segment_count} segments ({format_counts(motion_summary['segment_counts'])}), "
        f"{motion_summary['distance_m']:.1f} m in {duration_s:.1f} s"
    )
    if not should_list_segments:
        return
    for segment in document[MOTION_SECTION_NAME]:
        print(
            f"    {segment['start_s']:8.1f} - {segment['end_s']:8.1f} s  {describe_motion(segment)}"
        )
