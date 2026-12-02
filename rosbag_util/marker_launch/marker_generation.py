"""Runs a launch file on a replay of the bag and records the markers it publishes.

    launch (sim time)  ->  ros2 bag record (Marker / MarkerArray topics, sim time)
                       ->  ros2 bag play <bag> --clock  (the bag's own marker topics left out)

The recording goes to <bag>/<markers_launch.output_dirname>/. Its receive times are the replay's
sim time, which is the original bag's time, so the generated markers line up with the bag.
Everything runs in its own DDS domain with discovery limited to this machine.
"""

import os
import shutil
import sys
import tempfile
import time

import rosbag2_py

from rosbag_util.bags.ignore_file import create_ignore_file
from rosbag_util.marker_launch.ros_process import RosProcess, RosProcessError
from rosbag_util.recap.marker_reader import MESSAGE_CLASSES
from rosbag_util.settings import (
    MARKERS_LAUNCH_CLOCK_HZ,
    MARKERS_LAUNCH_FINISH_WAIT_S,
    MARKERS_LAUNCH_OUTPUT_DIRNAME,
    MARKERS_LAUNCH_PLAY_RATE,
    MARKERS_LAUNCH_READY_TIMEOUT_S,
    MARKERS_LAUNCH_RECORD_START_WAIT_S,
    MARKERS_LAUNCH_ROS_DOMAIN_ID,
    MARKERS_LAUNCH_STARTUP_WAIT_S,
    MARKERS_LAUNCH_STOP_TIMEOUT_S,
)

WRAPPER_LAUNCH_FILE = os.path.join(os.path.dirname(__file__), "sim_time_wrapper.launch.py")
BAG_METADATA_FILENAME = "metadata.yaml"
LOGS_DIRNAME = "logs"
CLOCK_TOPIC = "/clock"
NANOSECONDS_TO_SECONDS = 1e-9
# playing may take longer than the bag (start-up, slow disks); fail only far beyond that
PLAY_TIMEOUT_FACTOR = 2.0
PLAY_TIMEOUT_MARGIN_S = 60.0


class MarkerGenerationError(RuntimeError):
    pass


def generated_bag_path(bag_path):
    return os.path.join(bag_path, MARKERS_LAUNCH_OUTPUT_DIRNAME)


def remove_generated_bag(bag_path):
    """Removes an earlier recording; refuses folders that are not a bag (or empty)."""
    output_path = generated_bag_path(bag_path)
    if not os.path.exists(output_path):
        return
    contents = os.listdir(output_path)
    if contents and BAG_METADATA_FILENAME not in contents:
        raise MarkerGenerationError(f"{output_path} exists and is not a bag; move it away")
    shutil.rmtree(output_path)


def isolated_environment():
    environment = dict(os.environ)
    environment["ROS_DOMAIN_ID"] = str(MARKERS_LAUNCH_ROS_DOMAIN_ID)
    environment["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    return environment


def read_bag_topics(bag_path):
    """({topic: type}, duration [s]) of a bag."""
    metadata = rosbag2_py.Info().read_metadata(bag_path, "")
    topic_types = {
        entry.topic_metadata.name: entry.topic_metadata.type
        for entry in metadata.topics_with_message_count
    }
    return topic_types, metadata.duration.nanoseconds * NANOSECONDS_TO_SECONDS


def launch_command(markers_launch):
    return [
        "ros2",
        "launch",
        WRAPPER_LAUNCH_FILE,
        f"markers_launch_file:={markers_launch.launch_file}",
        "use_sim_time:=true",
        *markers_launch.arguments,
    ]


def record_command(output_path):
    return [
        "ros2", "bag", "record", "--use-sim-time", "--disable-keyboard-controls",
        "--output", output_path, "--topic-types", *MESSAGE_CLASSES,
    ]  # fmt: skip


def play_command(bag_path, topic_types):
    # the bag's own markers and clock would be recorded again / fight the replay clock
    excluded_topics = [
        name for name, type_name in topic_types.items() if type_name in MESSAGE_CLASSES
    ]
    if CLOCK_TOPIC in topic_types:
        excluded_topics.append(CLOCK_TOPIC)
    command = [
        "ros2", "bag", "play", bag_path, "--disable-keyboard-controls",
        "--clock", str(MARKERS_LAUNCH_CLOCK_HZ), "--rate", str(MARKERS_LAUNCH_PLAY_RATE),
    ]  # fmt: skip
    if excluded_topics:
        command += ["--exclude-topics", *excluded_topics]
    return command


def wait_until_ready(launch, markers_launch):
    if markers_launch.ready_pattern:
        launch.wait_for_log_line(markers_launch.ready_pattern, MARKERS_LAUNCH_READY_TIMEOUT_S)
    else:
        launch.wait_running(MARKERS_LAUNCH_STARTUP_WAIT_S)


def run_replay(bag_path, markers_launch, output_path, log_directory):
    topic_types, duration_s = read_bag_topics(bag_path)
    environment = isolated_environment()
    started = []
    try:
        launch = RosProcess("launch", launch_command(markers_launch), log_directory, environment)
        started.append(launch)
        print(f"  waiting for {os.path.basename(markers_launch.launch_file)} to start")
        wait_until_ready(launch, markers_launch)
        recorder = RosProcess("record", record_command(output_path), log_directory, environment)
        started.append(recorder)
        recorder.wait_running(MARKERS_LAUNCH_RECORD_START_WAIT_S)
        print(f"  playing {duration_s:.0f} s at rate {MARKERS_LAUNCH_PLAY_RATE:g}")
        player = RosProcess("play", play_command(bag_path, topic_types), log_directory, environment)
        started.append(player)
        play_timeout_s = duration_s / MARKERS_LAUNCH_PLAY_RATE * PLAY_TIMEOUT_FACTOR
        player.wait_finished(play_timeout_s + PLAY_TIMEOUT_MARGIN_S)
        time.sleep(MARKERS_LAUNCH_FINISH_WAIT_S)
        launch.require_running()
    finally:
        # recorder first, so it closes the bag cleanly before the publishers disappear
        for process in reversed(started):
            process.stop(MARKERS_LAUNCH_STOP_TIMEOUT_S)
    if not os.path.isfile(os.path.join(output_path, BAG_METADATA_FILENAME)):
        raise MarkerGenerationError(f"the recorder wrote no bag, see {recorder.log_path}")


def generate_markers(bag_path, markers_launch):
    """Records the markers of markers_launch into <bag>/<output_dirname>/ and returns its path.
    The process logs end up in its logs/ folder when it is kept; on failure they stay in a
    temporary folder named in the error. Raises MarkerGenerationError or RosProcessError."""
    remove_generated_bag(bag_path)
    output_path = generated_bag_path(bag_path)
    log_directory = tempfile.mkdtemp(prefix="rosbag_recap_launch_")
    try:
        run_replay(bag_path, markers_launch, output_path, log_directory)
    except RosProcessError:
        raise  # names the log file, which is kept for reading
    except Exception:
        shutil.rmtree(log_directory, ignore_errors=True)
        raise
    # a kept recording must not count as a change of the bag, nor show up as a bag of its own
    create_ignore_file(output_path, "markers generated by bag_recap.py --markers-launch")
    if markers_launch.keep_generated_bag:
        shutil.move(log_directory, os.path.join(output_path, LOGS_DIRNAME))
    else:
        shutil.rmtree(log_directory, ignore_errors=True)
    return output_path


def discard_generated_markers(bag_path):
    try:
        remove_generated_bag(bag_path)
    except (OSError, MarkerGenerationError) as error:
        print(f"  WARNING: cannot remove the generated markers: {error}", file=sys.stderr)
