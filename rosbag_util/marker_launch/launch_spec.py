"""What --markers-launch asks for: the launch file, its arguments and when it is ready."""

import os
import re
from dataclasses import dataclass

from rosbag_util.caching.fingerprint import fingerprint_path

LAUNCH_ARGUMENT_SEPARATOR = ":="


@dataclass(frozen=True)
class MarkersLaunch:
    launch_file: str  # absolute path
    arguments: tuple[str, ...]  # "name:=value", passed on to the launch file
    ready_pattern: str | None  # regex of a launch log line that says the nodes are ready
    keep_generated_bag: bool

    def settings(self):
        """What the recap depends on (the ready pattern and keeping the bag do not change it).
        The checksum makes an edited launch file regenerate the recap; files it includes are
        not covered (use --force after changing those)."""
        return {
            "launch_file": self.launch_file,
            "launch_file_checksum": fingerprint_path(self.launch_file),
            "arguments": list(self.arguments),
        }


def parse_markers_launch(launch_file, arguments, ready_pattern, keep_generated_bag):
    """Raises ValueError for a missing launch file, a bad regex or an argument without ':='."""
    if not os.path.isfile(launch_file):
        raise ValueError(f"launch file not found: {launch_file}")
    if ready_pattern:
        try:
            re.compile(ready_pattern)
        except re.error as error:
            raise ValueError(
                f"--launch-ready '{ready_pattern}' is not a valid regex: {error}"
            ) from error
    for argument in arguments:
        name, separator, _ = argument.partition(LAUNCH_ARGUMENT_SEPARATOR)
        if not separator or not name:
            raise ValueError(f"launch argument '{argument}' is not NAME:=VALUE")
    return MarkersLaunch(
        launch_file=os.path.abspath(launch_file),
        arguments=tuple(arguments),
        ready_pattern=ready_pattern,
        keep_generated_bag=keep_generated_bag,
    )


def add_markers_launch_arguments(parser):
    group = parser.add_argument_group("generated markers")
    group.add_argument(
        "--markers-launch",
        dest="markers_launch_file",
        metavar="FILE",
        help="launch file run on a replay of each bag (sim time); its markers are recapped too",
    )
    group.add_argument(
        "--launch-arg",
        action="append",
        default=[],
        metavar="NAME:=VALUE",
        help="argument for the launch file (repeatable)",
    )
    group.add_argument(
        "--launch-ready",
        metavar="REGEX",
        help="play the bag once a launch log line matches REGEX (default: after a fixed wait)",
    )
    group.add_argument(
        "--keep-generated-markers",
        action="store_true",
        help="keep the recorded markers bag (and the launch logs) in <bag>/markers_bag/",
    )


def markers_launch_from_arguments(parser, arguments):
    """The MarkersLaunch of the parsed options, or None; exits through parser.error."""
    if arguments.markers_launch_file:
        try:
            return parse_markers_launch(
                arguments.markers_launch_file,
                arguments.launch_arg,
                arguments.launch_ready,
                arguments.keep_generated_markers,
            )
        except ValueError as error:
            parser.error(str(error))
    elif arguments.launch_arg or arguments.launch_ready or arguments.keep_generated_markers:
        parser.error(
            "--launch-arg, --launch-ready and --keep-generated-markers need --markers-launch"
        )
    return None
