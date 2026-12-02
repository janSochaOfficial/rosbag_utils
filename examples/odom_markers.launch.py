"""Example launch file for bag_recap.py --markers-launch. Copy it into launch/ (ignored by git)
and replace the process with your own nodes: detectors, trackers, anything publishing markers.

    python3 programs/bag_recap.py BAG_DIR \\
        --markers-launch examples/odom_markers.launch.py \\
        --launch-ready "odom_markers ready" --launch-arg milestone_m:=5.0

Nodes started with launch_ros Node get use_sim_time from bag_recap. A plain process like the
one below has to take it from the use_sim_time launch argument itself.
"""

import os

from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration

from launch import LaunchDescription

NODE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "odom_markers_node.py")
PARAMETER_NAMES = ("use_sim_time", "odom_topic", "milestone_m", "milestone_lifetime_s")


def generate_launch_description():
    parameter_arguments = []
    for name in PARAMETER_NAMES:
        parameter_arguments += ["-p", [f"{name}:=", LaunchConfiguration(name)]]
    return LaunchDescription(
        [
            DeclareLaunchArgument("use_sim_time", default_value="true"),
            DeclareLaunchArgument("odom_topic", default_value="/odom"),
            DeclareLaunchArgument("milestone_m", default_value="10.0"),
            DeclareLaunchArgument("milestone_lifetime_s", default_value="5.0"),
            ExecuteProcess(
                cmd=["python3", NODE_SCRIPT, "--ros-args", *parameter_arguments],
                output="screen",
            ),
        ]
    )
