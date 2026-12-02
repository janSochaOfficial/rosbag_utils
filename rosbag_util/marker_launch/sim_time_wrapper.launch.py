"""Starts the --markers-launch file with use_sim_time set on every node it launches.

    ros2 launch sim_time_wrapper.launch.py markers_launch_file:=/abs/file.launch.py [name:=value]

The other name:=value arguments reach the included file too, and so does use_sim_time:=true for
launch files that pass it on themselves (e.g. to processes started with ExecuteProcess).
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import AnyLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import SetParameter


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("markers_launch_file"),
            DeclareLaunchArgument("use_sim_time", default_value="true"),
            SetParameter(name="use_sim_time", value=True),
            IncludeLaunchDescription(
                AnyLaunchDescriptionSource(LaunchConfiguration("markers_launch_file"))
            ),
        ]
    )
