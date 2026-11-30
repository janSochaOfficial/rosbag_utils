"""Shows one image at a time with chafa; arrow keys jump through the bag by a time step."""

import bisect
import shutil
import subprocess
import sys

from rosbag_util.images.bag_image_reader import BagImageReader, Frame
from rosbag_util.images.image_encoding import UnsupportedImageError
from rosbag_util.images.terminal_keys import is_valid_key_name, raw_terminal
from rosbag_util.settings import (
    CHAFA_ARGUMENTS,
    IMAGE_ESCAPE_DELAY_MILLISECONDS,
    IMAGE_HELP_TEXT,
    IMAGE_KEY_BACKWARD,
    IMAGE_KEY_FIRST,
    IMAGE_KEY_FORWARD,
    IMAGE_KEY_LARGER_STEP,
    IMAGE_KEY_LAST,
    IMAGE_KEY_NEXT_TOPIC,
    IMAGE_KEY_QUIT,
    IMAGE_KEY_SMALLER_STEP,
    IMAGE_MAX_WIDTH,
    IMAGE_STEP_PRESETS_SECONDS,
    IMAGES_CONFIG,
    NANOSECONDS_PER_SECOND,
    SettingsError,
)

CHAFA_EXECUTABLE = "chafa"
STATUS_LINE_COUNT = 2
RESIZE_POLL_SECONDS = 0.2
MILLISECONDS_PER_SECOND = 1000
ENTER_ALTERNATE_SCREEN = "\x1b[?1049h\x1b[?25l"
LEAVE_ALTERNATE_SCREEN = "\x1b[?25h\x1b[?1049l"
CLEAR_SCREEN = "\x1b[H\x1b[2J"
MOVE_TO_ROW = "\x1b[{row};1H"
REVERSE_VIDEO = "\x1b[7m"
RESET_ATTRIBUTES = "\x1b[0m"
CLEAR_TO_LINE_END = "\x1b[K"

KEY_ACTIONS = {
    "forward": IMAGE_KEY_FORWARD,
    "backward": IMAGE_KEY_BACKWARD,
    "larger_step": IMAGE_KEY_LARGER_STEP,
    "smaller_step": IMAGE_KEY_SMALLER_STEP,
    "first": IMAGE_KEY_FIRST,
    "last": IMAGE_KEY_LAST,
    "next_topic": IMAGE_KEY_NEXT_TOPIC,
    "quit": IMAGE_KEY_QUIT,
}


def build_key_map() -> dict[str, str]:
    key_map = {}
    for action, key_names in KEY_ACTIONS.items():
        for key_name in key_names:
            if not is_valid_key_name(str(key_name)):
                raise SettingsError(f"{IMAGES_CONFIG.path}: unknown key name '{key_name}'")
            name = str(key_name) if len(str(key_name)) == 1 else str(key_name).lower()
            key_map[name] = action
    return key_map


def seconds_to_ns(seconds: float) -> int:
    return round(seconds * NANOSECONDS_PER_SECOND)


class ImageBrowser:
    def __init__(self, reader: BagImageReader, step_seconds: float):
        self.reader = reader
        self.step_seconds = step_seconds
        self.frame: Frame | None = None
        self.status_message = ""
        self.key_map = build_key_map()
        self.rendered_size = None

    # ------------------------------------------------------------------ navigation
    def move(self, step_count: int) -> None:
        """step_count > 0 forward, < 0 backward; held keys arrive as one bigger move."""
        if self.frame is None:
            return
        current_ns = self.frame.timestamp_ns
        target_ns = current_ns + step_count * seconds_to_ns(self.step_seconds)
        if step_count > 0:
            frame = self.reader.first_frame_at_or_after(target_ns)
            if frame is None:
                frame = self.reader.last_frame_before(self.reader.end_ns + 1)
                self.status_message = "end of bag"
        else:
            frame = self.reader.first_frame_at_or_after(target_ns)
            if frame is None or frame.timestamp_ns >= current_ns:
                # step shorter than the frame interval: go to the previous frame instead
                frame = self.reader.last_frame_before(current_ns)
            if frame is None or target_ns <= self.reader.start_ns:
                self.status_message = "start of bag"
        if frame is not None:
            self.frame = frame

    def go_to_first(self) -> None:
        self.frame = self.reader.first_frame_at_or_after(self.reader.start_ns) or self.frame

    def go_to_last(self) -> None:
        self.frame = self.reader.last_frame_before(self.reader.end_ns + 1) or self.frame

    def change_step(self, direction: int) -> None:
        presets = IMAGE_STEP_PRESETS_SECONDS
        if direction > 0:
            index = bisect.bisect_right(presets, self.step_seconds)
            self.step_seconds = presets[min(index, len(presets) - 1)]
        else:
            index = bisect.bisect_left(presets, self.step_seconds) - 1
            self.step_seconds = presets[max(index, 0)]

    def next_topic(self) -> None:
        topics = self.reader.image_topics
        position_ns = self.frame.timestamp_ns if self.frame else self.reader.start_ns
        self.reader.select_topic(topics[(topics.index(self.reader.topic) + 1) % len(topics)])
        self.frame = self.reader.first_frame_at_or_after(position_ns) or (
            self.reader.last_frame_before(self.reader.end_ns + 1)
        )
        if self.frame is None:
            self.status_message = f"no messages on {self.reader.topic}"

    def handle_keys(self, key_names: list[str]) -> bool:
        """Returns False to quit."""
        actions = [self.key_map[name] for name in key_names if name in self.key_map]
        if "quit" in actions:
            return False
        step_count = 0
        for action in actions:
            if action in ("forward", "backward"):
                step_count += 1 if action == "forward" else -1
                continue
            if step_count:  # apply moves gathered so far before a different action
                self.move(step_count)
                step_count = 0
            if action == "larger_step":
                self.change_step(1)
            elif action == "smaller_step":
                self.change_step(-1)
            elif action == "first":
                self.go_to_first()
            elif action == "last":
                self.go_to_last()
            elif action == "next_topic":
                self.next_topic()
        if step_count:
            self.move(step_count)
        return True

    # ------------------------------------------------------------------ drawing
    def render(self) -> None:
        columns, rows = shutil.get_terminal_size()
        self.rendered_size = (columns, rows)
        image_rows = max(1, rows - STATUS_LINE_COUNT)
        output = [CLEAR_SCREEN]
        if self.frame is not None:
            output.append(self.chafa_output(columns, image_rows))
        output.append(MOVE_TO_ROW.format(row=rows - 1))
        output.append(self.status_text()[:columns] + CLEAR_TO_LINE_END)
        output.append(MOVE_TO_ROW.format(row=rows))
        output.append(REVERSE_VIDEO + IMAGE_HELP_TEXT[:columns].ljust(columns) + RESET_ATTRIBUTES)
        sys.stdout.write("".join(output))
        sys.stdout.flush()
        self.status_message = ""

    def chafa_output(self, columns: int, rows: int) -> str:
        try:
            image_bytes = self.frame.chafa_input(IMAGE_MAX_WIDTH)
        except UnsupportedImageError as error:
            return str(error)
        result = subprocess.run(
            [CHAFA_EXECUTABLE, "--size", f"{columns}x{rows}", *CHAFA_ARGUMENTS, "-"],
            input=image_bytes,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            return "chafa failed: " + result.stderr.decode(errors="replace").strip()
        return result.stdout.decode(errors="replace")

    def status_text(self) -> str:
        parts = [self.reader.topic or "", f"step {self.step_seconds:g} s"]
        if self.frame is not None:
            offset_s = (self.frame.timestamp_ns - self.reader.start_ns) / NANOSECONDS_PER_SECOND
            duration_s = (self.reader.end_ns - self.reader.start_ns) / NANOSECONDS_PER_SECOND
            parts[1:1] = [f"t+{offset_s:.2f} / {duration_s:.1f} s", self.frame.description()]
        if self.status_message:
            parts.append(self.status_message)
        return "  |  ".join(parts)

    # ------------------------------------------------------------------ main loop
    def run(self, start_offset_seconds: float) -> None:
        self.frame = self.reader.first_frame_at_or_after(
            self.reader.start_ns + seconds_to_ns(start_offset_seconds)
        ) or self.reader.last_frame_before(self.reader.end_ns + 1)
        if self.frame is None:
            self.status_message = f"no messages on {self.reader.topic}"
        sys.stdout.write(ENTER_ALTERNATE_SCREEN)
        try:
            with raw_terminal() as keys:
                self.render()
                while True:
                    key_names = keys.wait_for_keys(
                        RESIZE_POLL_SECONDS,
                        IMAGE_ESCAPE_DELAY_MILLISECONDS / MILLISECONDS_PER_SECOND,
                    )
                    if key_names:
                        if not self.handle_keys(key_names):
                            break
                        self.render()
                    elif shutil.get_terminal_size() != self.rendered_size:
                        self.render()
        finally:
            sys.stdout.write(LEAVE_ALTERNATE_SCREEN)
            sys.stdout.flush()
