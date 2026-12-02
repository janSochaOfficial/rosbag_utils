"""Plain values describing a visualization_msgs/Marker: type name, colour, position."""

from visualization_msgs.msg import Marker

# type constants share their numbers with the action constants, so they are listed by name
MARKER_TYPE_NAMES = (
    "ARROW",
    "CUBE",
    "SPHERE",
    "CYLINDER",
    "LINE_STRIP",
    "LINE_LIST",
    "CUBE_LIST",
    "SPHERE_LIST",
    "POINTS",
    "TEXT_VIEW_FACING",
    "MESH_RESOURCE",
    "TRIANGLE_LIST",
    "ARROW_STRIP",
)
TYPE_NAMES_BY_VALUE = {
    getattr(Marker, name): name.lower() for name in MARKER_TYPE_NAMES if hasattr(Marker, name)
}
COLOR_CHANNEL_MAX = 255


def marker_type_name(marker):
    return TYPE_NAMES_BY_VALUE.get(marker.type, f"type_{marker.type}")


def color_hex(color):
    """#rrggbbaa"""
    channels = (color.r, color.g, color.b, color.a)
    return "#" + "".join(
        f"{round(min(max(channel, 0.0), 1.0) * COLOR_CHANNEL_MAX):02x}" for channel in channels
    )


def rotate_by_quaternion(orientation, vector):
    """vector rotated by a unit quaternion: v + 2 w (q x v) + 2 q x (q x v)."""
    qx, qy, qz, qw = orientation.x, orientation.y, orientation.z, orientation.w
    vx, vy, vz = vector
    cx, cy, cz = qy * vz - qz * vy, qz * vx - qx * vz, qx * vy - qy * vx
    dx, dy, dz = qy * cz - qz * cy, qz * cx - qx * cz, qx * cy - qy * cx
    return (vx + 2 * (qw * cx + dx), vy + 2 * (qw * cy + dy), vz + 2 * (qw * cz + dz))


def marker_position(marker):
    """Where the marker is drawn in its header frame: its pose, or for list types (points,
    line lists, ...) the centre of its points."""
    origin = marker.pose.position
    if not marker.points:
        return (origin.x, origin.y, origin.z)
    point_count = len(marker.points)
    centre = (
        sum(point.x for point in marker.points) / point_count,
        sum(point.y for point in marker.points) / point_count,
        sum(point.z for point in marker.points) / point_count,
    )
    offset = rotate_by_quaternion(marker.pose.orientation, centre)
    return (origin.x + offset[0], origin.y + offset[1], origin.z + offset[2])


def position_dict(position):
    return {"x": position[0], "y": position[1], "z": position[2]}
