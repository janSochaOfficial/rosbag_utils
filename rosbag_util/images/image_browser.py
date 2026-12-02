"""Shows one image at a time with chafa; arrow keys jump through the bag by a time step.

Rendering runs on background threads (see frame_buffer.py): the screen shows a loading text
until the current frame is ready, and the neighbouring frames are rendered ahead of time.
"""

import bisect
import shutil
import subprocess
import sys

from rosbag_util.images.bag_image_reader import BagImageReader, Frame
from rosbag_util.images.frame_buffer import FramePrefetcher, RenderBuffer, RenderKey
from rosbag_util.images.image_encoding import UnsupportedImageError
from rosbag_util.images.terminal_keys import is_valid_key_name, raw_terminal
from rosbag_util.settings import (
    CHAFA_ARGUMENTS,
    IMAGE_BUFFER_MAX_FRAMES,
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
    IMAGE_LOADING_TEXT,
    IMAGE_MAX_WIDTH,
    IMAGE_PREFETCH_STEPS,
    IMAGE_RENDER_THREADS,
    IMAGE_STEP_PRESETS_SECONDS,
    IMAGES_CONFIG,
    NANOSECONDS_PER_SECOND,
    SettingsError,
)

CHAFA_EXECUTABLE = "chafa"
STATUS_LINE_COUNT = 2
RESIZE_POLL_SECONDS = 0.2
LOADING_POLL_SECONDS = 0.02  # how often to check whether the frame being waited for is ready
SINGLE_STEP = 1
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


def render_frame(frame: Frame, columns: int, rows: int) -> str:
    """chafa output for the frame (or an error text in its place). Runs on worker threads."""
    try:
        image_bytes = frame.chafa_input(IMAGE_MAX_WIDTH)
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


class ImageBrowser:
    def __init__(self, reader: BagImageReader, step_seconds: float):
        self.reader = reader
        self.step_seconds = step_seconds
        self.frame: Frame | None = None
        self.status_message = ""
        self.key_map = build_key_map()
        self.rendered_size = None
        self.focused_key: RenderKey | None = None
        self.waiting_for_render = False  # the current frame is still being rendered
        self.render_buffer = RenderBuffer(
            render_frame, IMAGE_RENDER_THREADS, IMAGE_BUFFER_MAX_FRAMES
        )
        self.prefetcher = FramePrefetcher(
            reader.bag_path, self.render_buffer, IMAGE_PREFETCH_STEPS, IMAGE_BUFFER_MAX_FRAMES
        )

    # ------------------------------------------------------------------ navigation
    def move(self, step_count: int) -> None:
        """step_count > 0 forward, < 0 backward; held keys arrive as one bigger move."""
        if self.frame is None:
            return
        step_ns = seconds_to_ns(self.step_seconds)
        result = None
        if abs(step_count) == SINGLE_STEP:
            result = self.prefetcher.lookup(
                self.reader.topic, self.frame.timestamp_ns, step_count, step_ns
            )
        if result is None:
            result = self.reader.step(self.frame.timestamp_ns, step_count, step_ns)
        frame, self.status_message = result
        if frame is not None:
            self.frame = frame

    def go_to_first(self) -> None:
        self.frame = self.reader.first_frame_at_or_after(self.reader.start_ns) or self.frame

    def go_to_last(self) -> None:
        self.frame = self.reader.last_frame() or self.frame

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
        self.frame = self.reader.first_frame_at_or_after(position_ns) or self.reader.last_frame()
        if self.frame is None:
            self.status_message = f"no messages on {self.reader.topic}"

    def handle_keys(self, key_names: list[str]) -> bool:
        """Returns False to quit."""
        self.status_message = ""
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
        self.waiting_for_render = False
        if self.frame is not None:
            image_output = self.buffered_image(columns, image_rows)
            if image_output is None:
                self.waiting_for_render = True
                image_output = self.loading_text(columns, image_rows)
            output.append(image_output)
        output.append(MOVE_TO_ROW.format(row=rows - 1))
        output.append(self.status_text()[:columns] + CLEAR_TO_LINE_END)
        output.append(MOVE_TO_ROW.format(row=rows))
        output.append(REVERSE_VIDEO + IMAGE_HELP_TEXT[:columns].ljust(columns) + RESET_ATTRIBUTES)
        sys.stdout.write("".join(output))
        sys.stdout.flush()

    def current_render_key(self, columns: int, rows: int) -> RenderKey:
        return (self.reader.topic, self.frame.timestamp_ns, columns, rows)

    def buffered_image(self, columns: int, rows: int) -> str | None:
        """The current frame's chafa output, or None while it is still being rendered. Also
        points the background work at the current frame and step."""
        key = self.current_render_key(columns, rows)
        if key != self.focused_key:
            self.focused_key = key
            self.render_buffer.focus(key)
        self.render_buffer.request(key, self.frame)
        self.prefetcher.follow(
            self.reader.topic,
            self.frame.timestamp_ns,
            seconds_to_ns(self.step_seconds),
            columns,
            rows,
        )
        return self.render_buffer.get(key)

    def loading_text(self, columns: int, rows: int) -> str:
        return MOVE_TO_ROW.format(row=rows // 2 + 1) + IMAGE_LOADING_TEXT.center(columns)[:columns]

    def needs_redraw(self) -> bool:
        """The terminal was resized, or the frame shown as loading has been rendered."""
        if shutil.get_terminal_size() != self.rendered_size:
            return True
        return self.waiting_for_render and self.current_frame_ready()

    def current_frame_ready(self) -> bool:
        columns, rows = self.rendered_size
        key = self.current_render_key(columns, max(1, rows - STATUS_LINE_COUNT))
        return self.render_buffer.get(key) is not None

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
        self.frame = (
            self.reader.first_frame_at_or_after(
                self.reader.start_ns + seconds_to_ns(start_offset_seconds)
            )
            or self.reader.last_frame()
        )
        if self.frame is None:
            self.status_message = f"no messages on {self.reader.topic}"
        sys.stdout.write(ENTER_ALTERNATE_SCREEN)
        try:
            with raw_terminal() as keys:
                self.render()
                while True:
                    poll_seconds = (
                        LOADING_POLL_SECONDS if self.waiting_for_render else RESIZE_POLL_SECONDS
                    )
                    key_names = keys.wait_for_keys(
                        poll_seconds, IMAGE_ESCAPE_DELAY_MILLISECONDS / MILLISECONDS_PER_SECOND
                    )
                    if key_names:
                        if not self.handle_keys(key_names):
                            break
                        self.render()
                    elif self.needs_redraw():
                        self.render()
        finally:
            self.prefetcher.close()
            self.render_buffer.close()
            sys.stdout.write(LEAVE_ALTERNATE_SCREEN)
            sys.stdout.flush()
