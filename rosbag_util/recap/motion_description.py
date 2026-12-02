"""Plain-language descriptions of motion segments, shared by the terminal output and recap.md."""

TYPE_DISPLAY_NAMES = {
    "straight": "straight",
    "curve": "curve",
    "static_turn": "turn on the spot",
    "stop": "stop",
}


def format_counts(segment_counts):
    """e.g. '15 curve, 2 straight', in the order of TYPE_DISPLAY_NAMES."""
    return ", ".join(
        f"{segment_counts[type_name]} {display_name}"
        for type_name, display_name in TYPE_DISPLAY_NAMES.items()
        if type_name in segment_counts
    )


def format_durations(durations_by_type_s):
    return ", ".join(
        f"{display_name} {durations_by_type_s[type_name]:.1f} s"
        for type_name, display_name in TYPE_DISPLAY_NAMES.items()
        if type_name in durations_by_type_s
    )


def reverse_suffix(segment):
    return " in reverse" if segment.get("reverse") else ""


def describe_straight(segment):
    return (
        f"Straight {segment['distance_m']:.1f} m at {segment['speed_ms']:.2f} m/s"
        f"{reverse_suffix(segment)}"
    )


def describe_curve(segment):
    return (
        f"Curve {segment['direction']} {abs(segment['turn_deg']):.0f}° on a "
        f"{segment['radius_m']:.1f} m radius, {segment['distance_m']:.1f} m "
        f"at {segment['speed_ms']:.2f} m/s{reverse_suffix(segment)}"
    )


def describe_static_turn(segment):
    angular_speed = segment.get("angular_speed_dps")
    rate = f" at {angular_speed:.1f} °/s" if angular_speed is not None else ""
    return f"Turn on the spot {segment['direction']} {abs(segment['turn_deg']):.0f}°{rate}"


def describe_stop(segment):
    return f"Stop for {segment['duration_s']:.1f} s"


SEGMENT_DESCRIBERS = {
    "straight": describe_straight,
    "curve": describe_curve,
    "static_turn": describe_static_turn,
    "stop": describe_stop,
}


def describe_motion(segment):
    """e.g. 'Curve left 72° on a 6.3 m radius, 8.1 m at 0.94 m/s'."""
    return SEGMENT_DESCRIBERS[segment["type"]](segment)
