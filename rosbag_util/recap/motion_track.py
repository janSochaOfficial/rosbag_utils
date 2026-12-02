"""The odometry path resampled to an even rate, with the signals the motion recap needs."""

from dataclasses import dataclass

import numpy as np

from rosbag_util.odometry.resampling import resample_times, smooth
from rosbag_util.settings import (
    RECAP_MOVING_SPEED_MS,
    RECAP_POSITION_SMOOTH_S,
    RECAP_RATE_SMOOTH_S,
    RECAP_RESAMPLE_HZ,
)

MIN_TRACK_SAMPLES = 3


@dataclass(frozen=True)
class MotionTrack:
    """Arrays of equal length, one entry per resampled instant."""

    times_s: np.ndarray  # seconds from the bag start
    x_m: np.ndarray
    y_m: np.ndarray
    yaw_rad: np.ndarray  # unwrapped body heading, so differences give the total rotation
    speed_ms: np.ndarray  # always >= 0
    forward_speed_ms: np.ndarray  # along the heading: negative when reversing
    yaw_rate_rps: np.ndarray  # positive = counter-clockwise = left
    course_rate_rps: np.ndarray  # turn rate of the direction of travel, 0 while standing
    course_turned_rad: np.ndarray  # cumulative signed turn of the direction of travel
    travelled_m: np.ndarray  # cumulative distance from the first sample

    @property
    def sample_count(self):
        return len(self.times_s)


def course_increments(velocity_x, velocity_y):
    """Signed change of the direction of travel between consecutive samples, counted only while
    moving at both: the direction is noise when standing, and flips by 180° when the vehicle
    stops and drives off in reverse. The first entry is 0, so the array matches the samples."""
    course = np.arctan2(velocity_y, velocity_x)
    is_moving = np.hypot(velocity_x, velocity_y) >= RECAP_MOVING_SPEED_MS
    increments = np.angle(np.exp(1j * np.diff(course)))  # wrapped to [-pi, pi]
    increments[~(is_moving[1:] & is_moving[:-1])] = 0.0
    return np.concatenate(([0.0], increments))


def build_motion_track(odometry_rows, skip_s, time_origin_stamp):
    """odometry_rows: (stamp, x, y, yaw) rows from read_odom, stamps on the bag's clock.
    skip_s counts from the first odometry message."""
    first_stamp = float(odometry_rows[0, 0])
    odometry_rows = odometry_rows[odometry_rows[:, 0] >= first_stamp + skip_s]
    if len(odometry_rows) < MIN_TRACK_SAMPLES:
        raise RuntimeError("nothing left after --skip")
    stamps, raw_x, raw_y, raw_yaw = odometry_rows.T

    sample_stamps = resample_times(stamps[0], stamps[-1], RECAP_RESAMPLE_HZ)
    if len(sample_stamps) < MIN_TRACK_SAMPLES:
        raise RuntimeError("odometry covers too short a time")
    sample_period_s = 1.0 / RECAP_RESAMPLE_HZ

    def smoothed(values, window_s):
        return smooth(values, window_s, RECAP_RESAMPLE_HZ)

    x = smoothed(np.interp(sample_stamps, stamps, raw_x), RECAP_POSITION_SMOOTH_S)
    y = smoothed(np.interp(sample_stamps, stamps, raw_y), RECAP_POSITION_SMOOTH_S)
    # positions and yaw are smoothed lightly, so segment totals keep the whole turn; only the
    # rates that decide the labels get the wider window
    yaw = smoothed(np.interp(sample_stamps, stamps, np.unwrap(raw_yaw)), RECAP_POSITION_SMOOTH_S)
    velocity_x = np.gradient(x, sample_period_s)
    velocity_y = np.gradient(y, sample_period_s)
    forward_speed = velocity_x * np.cos(yaw) + velocity_y * np.sin(yaw)
    course_steps = course_increments(
        smoothed(velocity_x, RECAP_RATE_SMOOTH_S), smoothed(velocity_y, RECAP_RATE_SMOOTH_S)
    )

    return MotionTrack(
        times_s=sample_stamps - time_origin_stamp,
        x_m=x,
        y_m=y,
        yaw_rad=yaw,
        speed_ms=smoothed(np.hypot(velocity_x, velocity_y), RECAP_RATE_SMOOTH_S),
        forward_speed_ms=smoothed(forward_speed, RECAP_RATE_SMOOTH_S),
        yaw_rate_rps=smoothed(np.gradient(yaw, sample_period_s), RECAP_RATE_SMOOTH_S),
        course_rate_rps=smoothed(course_steps / sample_period_s, RECAP_RATE_SMOOTH_S),
        course_turned_rad=np.cumsum(course_steps),
        travelled_m=np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y))))),
    )
