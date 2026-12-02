#!/usr/bin/env python3
"""Example marker publisher for bag_recap.py --markers-launch, needing only ROS 2 itself.

Follows an odometry topic and publishes a MarkerArray on /odom_markers:
    position   a sphere at the current position, updated on every message
    milestone  a text "<N> m" where every milestone_m of travel was reached, shown for
               milestone_lifetime_s
Prints "odom_markers ready" once it is subscribed (for --launch-ready).
"""

import math

import rclpy
from builtin_interfaces.msg import Duration
from nav_msgs.msg import Odometry
from rclpy.node import Node
from visualization_msgs.msg import Marker, MarkerArray

OUTPUT_TOPIC = "/odom_markers"
QUEUE_DEPTH = 10
POSITION_DIAMETER_M = 0.5
TEXT_HEIGHT_M = 0.6
TEXT_HEIGHT_ABOVE_PATH_M = 1.0
OPAQUE = 1.0


class OdomMarkers(Node):
    def __init__(self):
        super().__init__("odom_markers")
        odom_topic = self.declare_parameter("odom_topic", "/odom").value
        self.milestone_m = self.declare_parameter("milestone_m", 10.0).value
        self.milestone_lifetime_s = self.declare_parameter("milestone_lifetime_s", 5.0).value
        self.publisher = self.create_publisher(MarkerArray, OUTPUT_TOPIC, QUEUE_DEPTH)
        self.create_subscription(Odometry, odom_topic, self.on_odometry, QUEUE_DEPTH)
        self.last_position = None
        self.travelled_m = 0.0
        self.milestones_reached = 0
        self.get_logger().info("odom_markers ready")

    def on_odometry(self, message):
        position = message.pose.pose.position
        if self.last_position is not None:
            self.travelled_m += math.dist(
                (position.x, position.y), (self.last_position.x, self.last_position.y)
            )
        self.last_position = position
        markers = [self.position_marker(message)]
        if self.travelled_m >= (self.milestones_reached + 1) * self.milestone_m:
            self.milestones_reached += 1
            markers.append(self.milestone_marker(message))
        self.publisher.publish(MarkerArray(markers=markers))

    def new_marker(self, message, namespace, marker_id, marker_type):
        marker = Marker(ns=namespace, id=marker_id, type=marker_type, action=Marker.ADD)
        marker.header = message.header
        marker.pose = message.pose.pose
        marker.color.a = OPAQUE
        return marker

    def position_marker(self, message):
        marker = self.new_marker(message, "position", 0, Marker.SPHERE)
        marker.scale.x = marker.scale.y = marker.scale.z = POSITION_DIAMETER_M
        marker.color.b = OPAQUE
        return marker

    def milestone_marker(self, message):
        marker = self.new_marker(
            message, "milestone", self.milestones_reached, Marker.TEXT_VIEW_FACING
        )
        marker.pose.position.z += TEXT_HEIGHT_ABOVE_PATH_M
        marker.scale.z = TEXT_HEIGHT_M
        marker.color.r = marker.color.g = OPAQUE
        marker.text = f"{self.milestones_reached * self.milestone_m:g} m"
        lifetime_s = self.milestone_lifetime_s
        marker.lifetime = Duration(sec=int(lifetime_s), nanosec=int(lifetime_s % 1 * 1e9))
        return marker


def main():
    rclpy.init()
    node = OdomMarkers()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
