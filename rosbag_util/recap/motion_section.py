"""The "motion" section: the odometry path as a list of stops, static turns, curves and straights.

Every segment has start_s / end_s / duration_s (seconds from the bag start, using the odometry
header stamps) and start / end poses (x, y in metres and yaw in degrees, in the
odometry frame). Then, by type:

    static_turn  direction, turn_deg (signed, + = left), angular_speed_dps
    curve        direction, radius_m, speed_ms, distance_m, turn_deg
    straight     speed_ms, distance_m
plus reverse on curves and straights when motion.detect_reverse is on.
    stop         nothing more
"""

import math
from collections import Counter

from rosbag_util.odometry.odom_reader import read_odom
from rosbag_util.recap.motion_classification import (
    MotionKind,
    classify_track,
    is_standing,
    relabel_segment,
)
from rosbag_util.recap.motion_runs import absorb_short_runs, join_equal_neighbours, runs_from_labels
from rosbag_util.recap.motion_track import build_motion_track
from rosbag_util.recap.recap_context import SectionResult
from rosbag_util.settings import RECAP_DETECT_REVERSE, RECAP_MIN_SEGMENT_S, RECAP_RESAMPLE_HZ

SECTION_NAME = "motion"
# header stamps further than this from the recording start are on another clock (e.g. sim time
# from a replay); they are then shifted so the first message lines up with the bag start
MAX_HEADER_CLOCK_OFFSET_S = 60.0
MOVING_KINDS = (MotionKind.CURVE, MotionKind.STRAIGHT)


def run_totals(track, run):
    """(signed turn [rad], distance [m], duration [s]) between the run's boundary samples. The
    turn is the body's rotation for stops and static turns, and the path's for moving runs."""
    start, end = run.start_index, run.end_index
    turn_angle = track.yaw_rad if is_standing(run.label) else track.course_turned_rad
    return (
        float(turn_angle[end] - turn_angle[start]),
        float(track.travelled_m[end] - track.travelled_m[start]),
        float(track.times_s[end] - track.times_s[start]),
    )


def pose_at(track, index):
    return {
        "x": float(track.x_m[index]),
        "y": float(track.y_m[index]),
        "yaw_deg": math.degrees(math.remainder(float(track.yaw_rad[index]), math.tau)),
    }


def describe_run(track, run):
    signed_turn, distance, duration = run_totals(track, run)
    label = run.label
    segment = {
        "type": label.kind.value,
        "start_s": float(track.times_s[run.start_index]),
        "end_s": float(track.times_s[run.end_index]),
        "duration_s": duration,
    }
    if label.direction is not None:
        segment["direction"] = label.direction.value
    if label.kind in MOVING_KINDS and RECAP_DETECT_REVERSE:
        segment["reverse"] = label.is_reverse
    if label.kind is MotionKind.CURVE:
        segment["radius_m"] = distance / abs(signed_turn)
    if label.kind in MOVING_KINDS:
        segment["speed_ms"] = distance / duration if duration > 0 else 0.0
        segment["distance_m"] = distance
    if label.kind in (MotionKind.CURVE, MotionKind.STATIC_TURN):
        segment["turn_deg"] = math.degrees(signed_turn)
    if label.kind is MotionKind.STATIC_TURN and duration > 0:
        segment["angular_speed_dps"] = math.degrees(abs(signed_turn)) / duration
    segment["start"] = pose_at(track, run.start_index)
    segment["end"] = pose_at(track, run.end_index)
    return segment


def segment_runs(track):
    min_samples = max(1, round(RECAP_MIN_SEGMENT_S * RECAP_RESAMPLE_HZ))
    runs = absorb_short_runs(runs_from_labels(classify_track(track)), min_samples)
    for run in runs:
        signed_turn, distance, _ = run_totals(track, run)
        run.label = relabel_segment(run.label, signed_turn, distance)
    return join_equal_neighbours(runs)


def summarize(track, segments):
    durations_by_type = Counter()
    for segment in segments:
        durations_by_type[segment["type"]] += segment["duration_s"]
    return {
        "start_s": float(track.times_s[0]),
        "end_s": float(track.times_s[-1]),
        "distance_m": float(track.travelled_m[-1]),
        "total_turn_deg": math.degrees(float(abs(track.yaw_rate_rps).sum()) / RECAP_RESAMPLE_HZ),
        "segment_counts": dict(Counter(segment["type"] for segment in segments)),
        "durations_by_type_s": dict(durations_by_type),
    }


def align_to_bag_clock(odometry_rows, time_origin_stamp):
    clock_offset_s = float(odometry_rows[0, 0]) - time_origin_stamp
    if abs(clock_offset_s) > MAX_HEADER_CLOCK_OFFSET_S:
        odometry_rows[:, 0] -= clock_offset_s
    return odometry_rows


def build_motion_section(context):
    odometry_rows = align_to_bag_clock(
        read_odom(context.bag_path, context.odom_topic), context.time_origin_stamp
    )
    track = build_motion_track(odometry_rows, context.skip_s, context.time_origin_stamp)
    segments = [describe_run(track, run) for run in segment_runs(track)]
    return SectionResult(items=segments, summary=summarize(track, segments))
