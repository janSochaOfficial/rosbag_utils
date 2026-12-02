"""Names a colour after the closest entry of markers.color_names in config/bag_recap.yaml."""

from rosbag_util.settings import RECAP_MARKER_COLOR_NAMES

HEX_BASE = 16
HEX_CHANNEL_DIGITS = 2
RGB_CHANNEL_COUNT = 3
HALF_CHANNEL_RANGE = 256
# "redmean" weights: a cheap approximation of perceived colour difference
RED_WEIGHT_BASE = 2
GREEN_WEIGHT = 4
BLUE_WEIGHT_BASE = 3


def parse_hex_rgb(hex_color):
    """'#rrggbb' or '#rrggbbaa' -> (r, g, b) in 0..255; alpha is ignored."""
    digits = hex_color.lstrip("#")
    return tuple(
        int(digits[index : index + HEX_CHANNEL_DIGITS], HEX_BASE)
        for index in range(0, RGB_CHANNEL_COUNT * HEX_CHANNEL_DIGITS, HEX_CHANNEL_DIGITS)
    )


NAMED_RGB = {name: parse_hex_rgb(hex_color) for name, hex_color in RECAP_MARKER_COLOR_NAMES.items()}


def color_distance(first_rgb, second_rgb):
    """Squared 'redmean' distance: RGB distance weighted the way the eye weighs the channels."""
    red_mean = (first_rgb[0] + second_rgb[0]) / 2
    red_difference, green_difference, blue_difference = (
        first - second for first, second in zip(first_rgb, second_rgb, strict=True)
    )
    return (
        (RED_WEIGHT_BASE + red_mean / HALF_CHANNEL_RANGE) * red_difference**2
        + GREEN_WEIGHT * green_difference**2
        + (BLUE_WEIGHT_BASE - red_mean / HALF_CHANNEL_RANGE) * blue_difference**2
    )


def closest_color_name(hex_color):
    rgb = parse_hex_rgb(hex_color)
    return min(NAMED_RGB, key=lambda name: color_distance(rgb, NAMED_RGB[name]))
