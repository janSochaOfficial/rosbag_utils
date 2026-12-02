"""Even-rate resampling and moving-average smoothing of odometry signals."""

import numpy as np


def resample_times(first_stamp, last_stamp, sample_rate_hz):
    return np.arange(first_stamp, last_stamp, 1.0 / sample_rate_hz)


def smooth(values, window_s, sample_rate_hz):
    """Centred moving average over window_s; edges are padded with the edge value."""
    window_samples = max(1, round(window_s * sample_rate_hz))
    if window_samples == 1 or len(values) < window_samples:
        return values
    kernel = np.ones(window_samples) / window_samples
    padding = (window_samples // 2, window_samples - 1 - window_samples // 2)
    padded = np.pad(values, padding, mode="edge")
    return np.convolve(padded, kernel, mode="valid")
