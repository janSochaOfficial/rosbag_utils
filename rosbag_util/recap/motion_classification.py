"""What the robot is doing at each instant, and the labels of whole segments.

    stop         standing still
    static_turn  standing, turning on the spot
    curve        moving with a turn radius up to straight_min_radius_m
    straight     moving on a larger radius

Standing samples are judged by the body's yaw rate. Moving ones by how fast the direction of
travel turns (course rate / speed = curvature of the path), not by the yaw: the odometry frame
may point sideways to the direction the vehicle drives. Directions are counter-clockwise = left,
of the body for static turns and of the path for curves.
"""

import enum
import math
from typing import NamedTuple

from rosbag_util.settings import (
    RECAP_DETECT_REVERSE,
    RECAP_MIN_CURVE_TURN_DEG,
    RECAP_MIN_STATIC_TURN_DEG,
    RECAP_MOVING_SPEED_MS,
    RECAP_STRAIGHT_MIN_RADIUS_M,
    RECAP_TURNING_RATE_DPS,
)

TURNING_RATE_RPS = math.radians(RECAP_TURNING_RATE_DPS)
MIN_STATIC_TURN_RAD = math.radians(RECAP_MIN_STATIC_TURN_DEG)
MIN_CURVE_TURN_RAD = math.radians(RECAP_MIN_CURVE_TURN_DEG)
STRAIGHT_MAX_CURVATURE = 1.0 / RECAP_STRAIGHT_MIN_RADIUS_M  # 1 / m


class MotionKind(enum.Enum):
    STOP = "stop"
    STATIC_TURN = "static_turn"
    CURVE = "curve"
    STRAIGHT = "straight"


class TurnDirection(enum.Enum):
    LEFT = "left"
    RIGHT = "right"


class MotionLabel(NamedTuple):
    kind: MotionKind
    direction: TurnDirection | None = None  # static turns and curves only
    is_reverse: bool = False  # curves and straights, only with detect_reverse


STOP_LABEL = MotionLabel(MotionKind.STOP)


def turn_direction(signed_turn):
    return TurnDirection.LEFT if signed_turn > 0 else TurnDirection.RIGHT


def label_standing(signed_turn, min_turn):
    if abs(signed_turn) < min_turn:
        return STOP_LABEL
    return MotionLabel(MotionKind.STATIC_TURN, turn_direction(signed_turn))


def label_moving(signed_turn, distance, is_reverse):
    """signed_turn / distance is the curvature: yaw rate / speed, or total turn / distance."""
    if abs(signed_turn) <= distance * STRAIGHT_MAX_CURVATURE:
        return MotionLabel(MotionKind.STRAIGHT, is_reverse=is_reverse)
    return MotionLabel(MotionKind.CURVE, turn_direction(signed_turn), is_reverse)


def classify_sample(speed, forward_speed, yaw_rate, course_rate):
    if speed < RECAP_MOVING_SPEED_MS:
        return label_standing(yaw_rate, TURNING_RATE_RPS)
    is_reverse = RECAP_DETECT_REVERSE and bool(forward_speed < 0)
    return label_moving(course_rate, speed, is_reverse)


def classify_track(track):
    return [
        classify_sample(*sample)
        for sample in zip(
            track.speed_ms,
            track.forward_speed_ms,
            track.yaw_rate_rps,
            track.course_rate_rps,
            strict=True,
        )
    ]


def is_standing(label):
    return label.kind in (MotionKind.STOP, MotionKind.STATIC_TURN)


def relabel_segment(label, signed_turn, distance):
    """A segment's label from its totals (body turn when standing, path turn when moving), once
    short pieces were merged into it: e.g. a curve that absorbed wiggles but turns only 5° over
    100 m is a straight line, and so is any bend smaller than min_curve_turn_deg."""
    if is_standing(label):
        return label_standing(signed_turn, MIN_STATIC_TURN_RAD)
    if abs(signed_turn) < MIN_CURVE_TURN_RAD:
        return MotionLabel(MotionKind.STRAIGHT, is_reverse=label.is_reverse)
    return label_moving(signed_turn, distance, label.is_reverse)
